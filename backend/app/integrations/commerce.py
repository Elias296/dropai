"""Shop platforms and payments (official APIs). Write calls only via approved actions.

* Shopify Admin GraphQL API – create product as DRAFT, verify order webhooks.
* WooCommerce REST API v3 – create product as draft, verify order webhooks.
* Stripe – Checkout Session for the own shop, webhook verification, refunds.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import time

from sqlmodel import Session

from ..security import get_secret
from .http import IntegrationError, client, require

SHOPIFY_API_VERSION = "2025-10"


# ------------------------------------------------------------------ Shopify
def _shopify(session: Session) -> tuple[str, str]:
    domain = get_secret(session, "shopify_store_domain").replace("https://", "").strip("/")
    token = get_secret(session, "shopify_admin_token")
    require(shopify_store_domain=domain, shopify_admin_token=token)
    return domain, token


def shopify_graphql(session: Session, query: str, variables: dict) -> dict:
    domain, token = _shopify(session)
    with client(timeout=30, headers={"X-Shopify-Access-Token": token}) as c:
        r = c.post(f"https://{domain}/admin/api/{SHOPIFY_API_VERSION}/graphql.json",
                   json={"query": query, "variables": variables})
    if r.status_code != 200:
        raise IntegrationError(f"Shopify HTTP {r.status_code}: {r.text[:300]}")
    body = r.json()
    if body.get("errors"):
        raise IntegrationError(f"Shopify: {body['errors']}")
    return body["data"]


def shopify_create_draft_product(session: Session, title: str, description_html: str, price: float,
                                 image_urls: list[str], product_type: str = "", tags: list[str] | None = None) -> dict:
    data = shopify_graphql(session, """
      mutation create($product: ProductCreateInput!, $media: [CreateMediaInput!]) {
        productCreate(product: $product, media: $media) {
          product { id variants(first: 1) { nodes { id } } }
          userErrors { field message }
        }
      }""", {
        "product": {"title": title, "descriptionHtml": description_html, "productType": product_type,
                    "tags": tags or [], "status": "DRAFT"},
        "media": [{"originalSource": u, "mediaContentType": "IMAGE"} for u in image_urls[:5]
                  if u.startswith("http")],
    })
    res = data["productCreate"]
    if res["userErrors"]:
        raise IntegrationError(f"Shopify: {res['userErrors']}")
    product = res["product"]
    variant_id = product["variants"]["nodes"][0]["id"]
    upd = shopify_graphql(session, """
      mutation price($productId: ID!, $variants: [ProductVariantsBulkInput!]!) {
        productVariantsBulkUpdate(productId: $productId, variants: $variants) { userErrors { message } }
      }""", {"productId": product["id"], "variants": [{"id": variant_id, "price": f"{price:.2f}"}]})
    errors = upd["productVariantsBulkUpdate"]["userErrors"]
    return {"external_id": product["id"], "status": "DRAFT", "price_errors": errors}


def shopify_verify_webhook(body: bytes, hmac_header: str, secret: str) -> bool:
    digest = base64.b64encode(hmac.new(secret.encode(), body, hashlib.sha256).digest()).decode()
    return hmac.compare_digest(digest, hmac_header or "")


def shopify_test(session: Session) -> str:
    data = shopify_graphql(session, "{ shop { name } }", {})
    return f"Verbunden mit Shop „{data['shop']['name']}“"


# ------------------------------------------------------------------ WooCommerce
def _woo(session: Session) -> tuple[str, tuple[str, str]]:
    url = get_secret(session, "woocommerce_url").rstrip("/")
    ck, cs = get_secret(session, "woocommerce_consumer_key"), get_secret(session, "woocommerce_consumer_secret")
    require(woocommerce_url=url, woocommerce_consumer_key=ck, woocommerce_consumer_secret=cs)
    return url, (ck, cs)


def woo_create_draft_product(session: Session, title: str, description_html: str, short: str, price: float,
                             image_urls: list[str]) -> dict:
    url, auth = _woo(session)
    with client(timeout=30, auth=auth) as c:
        r = c.post(f"{url}/wp-json/wc/v3/products", json={
            "name": title, "type": "simple", "status": "draft", "regular_price": f"{price:.2f}",
            "description": description_html, "short_description": short,
            "images": [{"src": u} for u in image_urls[:5] if u.startswith("http")],
        })
    if r.status_code not in (200, 201):
        raise IntegrationError(f"WooCommerce HTTP {r.status_code}: {r.text[:300]}")
    return {"external_id": str(r.json().get("id")), "status": "draft"}


def woo_verify_webhook(body: bytes, signature: str, secret: str) -> bool:
    digest = base64.b64encode(hmac.new(secret.encode(), body, hashlib.sha256).digest()).decode()
    return hmac.compare_digest(digest, signature or "")


def woo_test(session: Session) -> str:
    url, auth = _woo(session)
    with client(auth=auth) as c:
        r = c.get(f"{url}/wp-json/wc/v3/system_status")
    if r.status_code != 200:
        raise IntegrationError(f"WooCommerce HTTP {r.status_code}")
    return "WooCommerce REST API erreichbar"


# ------------------------------------------------------------------ Stripe
def _stripe_key(session: Session) -> str:
    key = get_secret(session, "stripe_secret_key")
    require(stripe_secret_key=key)
    return key


def stripe_checkout_session(session: Session, order_number: str, items: list[dict], currency: str,
                            email: str, success_url: str, cancel_url: str) -> dict:
    """items: [{name, unit_amount_gross, quantity}] – amounts in EUR."""
    key = _stripe_key(session)
    form = {
        "mode": "payment",
        "success_url": success_url,
        "cancel_url": cancel_url,
        "customer_email": email,
        "metadata[order_number]": order_number,
        "payment_intent_data[metadata][order_number]": order_number,
    }
    for i, it in enumerate(items):
        form[f"line_items[{i}][quantity]"] = str(it["quantity"])
        form[f"line_items[{i}][price_data][currency]"] = currency.lower()
        form[f"line_items[{i}][price_data][unit_amount]"] = str(int(round(it["unit_amount_gross"] * 100)))
        form[f"line_items[{i}][price_data][product_data][name]"] = it["name"][:250]
    with client(timeout=30, auth=(key, "")) as c:
        r = c.post("https://api.stripe.com/v1/checkout/sessions", data=form)
    if r.status_code != 200:
        raise IntegrationError(f"Stripe HTTP {r.status_code}: {r.text[:300]}")
    body = r.json()
    return {"id": body["id"], "url": body["url"]}


def stripe_verify_webhook(payload: bytes, sig_header: str, secret: str, tolerance: int = 300) -> bool:
    parts = dict(p.split("=", 1) for p in (sig_header or "").split(",") if "=" in p)
    ts, sig = parts.get("t"), parts.get("v1")
    if not ts or not sig or abs(time.time() - int(ts)) > tolerance:
        return False
    expected = hmac.new(secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig)


def stripe_refund(session: Session, payment_intent: str, amount_eur: float | None) -> dict:
    key = _stripe_key(session)
    form = {"payment_intent": payment_intent}
    if amount_eur:
        form["amount"] = str(int(round(amount_eur * 100)))
    with client(timeout=30, auth=(key, "")) as c:
        r = c.post("https://api.stripe.com/v1/refunds", data=form)
    if r.status_code != 200:
        raise IntegrationError(f"Stripe Refund HTTP {r.status_code}: {r.text[:300]}")
    return {"refund_id": r.json()["id"], "status": r.json().get("status")}


def stripe_test(session: Session) -> str:
    key = _stripe_key(session)
    with client(auth=(key, "")) as c:
        r = c.get("https://api.stripe.com/v1/balance")
    if r.status_code != 200:
        raise IntegrationError(f"Stripe HTTP {r.status_code}")
    mode = "Testmodus" if key.startswith("sk_test") else "LIVE-Modus"
    return f"Stripe erreichbar ({mode})"
