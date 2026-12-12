"""Executors for every action type. Registered with the approval gate in actions.py.

Each executor receives ``simulate``. In simulation mode nothing leaves the
machine: the executor records what *would* happen and updates local state.
"""
from __future__ import annotations

from pathlib import Path

from sqlmodel import Session, select

from ..config import settings
from ..integrations import commerce, mailer, social
from ..integrations.cj import CJClient
from ..integrations.http import IntegrationError
from ..models import (
    ContentPost,
    Customer,
    Order,
    OrderItem,
    Product,
    Store,
    StoreProduct,
    SupplierOffer,
    Ticket,
    utcnow,
)
from .actions import ActionError, register_action


def _get(session: Session, model, id_):
    obj = session.get(model, id_)
    if not obj:
        raise ActionError(f"{model.__name__} #{id_} existiert nicht mehr")
    return obj


def _wrap(fn):
    try:
        return fn()
    except IntegrationError as exc:
        raise ActionError(str(exc)) from exc


# ------------------------------------------------------------------ high risk
@register_action("supplier.place_order", "high", "Verbindliche Bestellung beim Lieferanten (kostet Geld)")
def place_supplier_order(session: Session, payload: dict, simulate: bool, cfg: dict) -> dict:
    order = _get(session, Order, payload["order_id"])
    if order.status != "new":
        raise ActionError(f"Bestellung hat Status {order.status}")
    if order.payment_status not in ("paid", "simulated") and not simulate:
        raise ActionError("Kundenzahlung noch nicht bestätigt – keine Lieferantenbestellung")
    items = session.exec(select(OrderItem).where(OrderItem.order_id == order.id)).all()
    if simulate or order.is_simulated:
        order.supplier_order_id = f"SIM-{order.number}"
        order.tracking_number = f"SIMTRACK{order.id:06d}"
        order.carrier = "Simulierter Versand"
        result = {"simulated": True, "supplier_order_id": order.supplier_order_id}
    else:
        lines = []
        for it in items:
            offer = session.exec(select(SupplierOffer).where(SupplierOffer.product_id == it.product_id,
                                                             SupplierOffer.active == True)).first()  # noqa: E712
            if not offer or offer.platform != "cj" or not offer.variant_id:
                raise ActionError(f"Kein aktives CJ-Angebot mit Variante für „{it.title}“ – manuell bestellen")
            lines.append({"vid": offer.variant_id, "quantity": it.quantity})
        addr = order.shipping_address or {}
        cust = session.get(Customer, order.customer_id)
        method = payload.get("logistic_name") or "CJPacket Ordinary"
        data = _wrap(lambda: CJClient(session).create_order({
            "orderNumber": order.number, "shippingCountryCode": order.country, "shippingCountry": order.country,
            "shippingProvince": addr.get("state", ""), "shippingCity": addr.get("city", ""),
            "shippingZip": addr.get("zip", ""), "shippingAddress": addr.get("line1", ""),
            "shippingAddress2": addr.get("line2", ""), "shippingCustomerName": cust.name if cust else "",
            "shippingPhone": addr.get("phone", ""), "email": cust.email if cust else "",
            "logisticName": method, "fromCountryCode": "CN", "products": lines,
        }))
        order.supplier_order_id = str(data.get("orderId", ""))
        result = {"supplier_order_id": order.supplier_order_id, "cj_status": data.get("orderStatus"),
                  "note": "Bei CJ angelegt (payType 3). Bitte im CJ-Dashboard bezahlen."}
    order.status = "forwarded"
    order.forwarded_at = utcnow()
    session.add(order)
    session.commit()
    return result


@register_action("payment.refund", "high", "Rückerstattung an Kund:in (Geldbewegung)")
def refund(session: Session, payload: dict, simulate: bool, cfg: dict) -> dict:
    order = _get(session, Order, payload["order_id"])
    amount = float(payload.get("amount") or order.total - order.refunded_amount)
    if amount <= 0 or amount > order.total - order.refunded_amount + 0.001:
        raise ActionError("Ungültiger Erstattungsbetrag")
    if simulate or order.is_simulated:
        result = {"simulated": True, "amount": amount}
    elif order.payment_provider == "stripe" and order.payment_ref:
        result = _wrap(lambda: commerce.stripe_refund(session, order.payment_ref, amount))
    else:
        raise ActionError("Zahlung lief nicht über Stripe – bitte beim Zahlungsanbieter manuell erstatten und "
                          "danach als erstattet markieren.")
    order.refunded_amount = round(order.refunded_amount + amount, 2)
    order.payment_status = "refunded" if order.refunded_amount >= order.total - 0.001 else "partially_refunded"
    if order.payment_status == "refunded":
        order.status = "refunded"
    session.add(order)
    session.commit()
    return result


@register_action("supplier.switch", "high", "Lieferant für ein Produkt wechseln")
def switch_supplier(session: Session, payload: dict, simulate: bool, cfg: dict) -> dict:
    new = _get(session, SupplierOffer, payload["offer_id"])
    for o in session.exec(select(SupplierOffer).where(SupplierOffer.product_id == new.product_id)).all():
        o.active = o.id == new.id
        session.add(o)
    product = _get(session, Product, new.product_id)
    product.purchase_price, product.shipping_cost = new.price, new.shipping_cost
    product.shipping_days_min, product.shipping_days_max = new.shipping_days_min, new.shipping_days_max
    session.add(product)
    session.commit()
    return {"active_offer": new.id, "price": new.price, "simulated": simulate}


@register_action("store.publish", "high", "Shop veröffentlichen (rechtliche Verantwortung)")
def publish_store(session: Session, payload: dict, simulate: bool, cfg: dict) -> dict:
    store = _get(session, Store, payload["store_id"])
    if not store.legal_reviewed:
        raise ActionError("Rechtstexte sind nicht als geprüft markiert – Veröffentlichung blockiert")
    # In simulation mode publishing is only rehearsed: the shop stays in preview (noindex, test checkout).
    store.published = not simulate
    session.add(store)
    session.commit()
    return {"published": store.published, "simulated": simulate,
            "url": f"{settings.public_base_url}/store/{store.slug}/"}


# ------------------------------------------------------------------ medium risk
@register_action("store.sync_product", "medium", "Produkt als Entwurf zu Shopify/WooCommerce übertragen")
def sync_product(session: Session, payload: dict, simulate: bool, cfg: dict) -> dict:
    sp = _get(session, StoreProduct, payload["store_product_id"])
    store = _get(session, Store, sp.store_id)
    html = "".join(f"<p>{para}</p>" for para in sp.description.split("\n\n")) + \
        "<ul>" + "".join(f"<li>{b}</li>" for b in sp.bullets) + "</ul>"
    if simulate:
        sp.external_id = f"SIM-{store.platform}-{sp.id}"
        result = {"simulated": True, "platform": store.platform}
    elif store.platform == "shopify":
        result = _wrap(lambda: commerce.shopify_create_draft_product(session, sp.title, html, sp.price, sp.images,
                                                                     sp.category))
        sp.external_id = result["external_id"]
    elif store.platform == "woocommerce":
        result = _wrap(lambda: commerce.woo_create_draft_product(session, sp.title, html, sp.seo_description,
                                                                 sp.price, sp.images))
        sp.external_id = result["external_id"]
    else:
        raise ActionError("Eigener Shop braucht keine Synchronisierung")
    session.add(sp)
    session.commit()
    return result


@register_action("product.update_price", "high", "Verkaufspreis ändern (finanzielle Entscheidung)")
def update_price(session: Session, payload: dict, simulate: bool, cfg: dict) -> dict:
    sp = _get(session, StoreProduct, payload["store_product_id"])
    old = sp.price
    sp.price = round(float(payload["price"]), 2)
    session.add(sp)
    session.commit()
    return {"old": old, "new": sp.price, "note": "Externe Shops ggf. erneut synchronisieren"}


@register_action("social.publish", "high", "Beitrag in sozialem Netzwerk veröffentlichen")
def publish_post(session: Session, payload: dict, simulate: bool, cfg: dict) -> dict:
    post = _get(session, ContentPost, payload["post_id"])
    if post.compliance.get("status") == "review" and not payload.get("compliance_ack"):
        raise ActionError("Werbetext hat Compliance-Hinweise – erst prüfen/anpassen")
    media = settings.media_dir / post.media_path.removeprefix("/media/") if post.media_path else None
    caption = post.caption + "\n\n" + " ".join(f"#{h}" for h in post.hashtags)
    if simulate:
        post.status, post.external_id = "published", f"SIM-{post.platform}-{post.id}"
        result = {"simulated": True}
    elif post.platform == "pinterest":
        if not media or media.suffix != ".png":
            raise ActionError("Pinterest braucht ein generiertes Bild")
        store = session.get(Store, post.store_id) if post.store_id else None
        link = f"{settings.public_base_url}/store/{store.slug}/?utm_source=pinterest&utm_content={post.utm_content}" \
            if store else settings.public_base_url
        result = _wrap(lambda: social.pinterest_create_pin(session, post.hook, caption, link, media))
    elif post.platform == "facebook":
        if not media or media.suffix != ".png":
            raise ActionError("Facebook-Post braucht ein generiertes Bild")
        result = _wrap(lambda: social.facebook_photo_post(session, caption, media))
    elif post.platform == "instagram_reels":
        if not media or media.suffix != ".png":
            raise ActionError("Automatisch nur Bild-Posts; Reels bitte über das Export-Paket posten")
        result = _wrap(lambda: social.instagram_image_post(session, caption,
                                                           f"{settings.public_base_url}{post.media_path}"))
    elif post.platform == "youtube_shorts":
        if not media or media.suffix != ".mp4":
            raise ActionError("Erst Video rendern")
        result = _wrap(lambda: social.youtube_upload(session, post.hook + " #shorts", caption, media, post.hashtags))
    else:
        post.status = "exported"
        session.add(post)
        session.commit()
        return {"exported": True, "note": "TikTok: kein API-Zugang – Export-Paket herunterladen und manuell posten"}
    if not simulate:
        post.external_id = result.get("external_id", "")
        post.status = "published"
    post.published_at = utcnow()
    session.add(post)
    session.commit()
    return result


@register_action("email.send_customer", "medium", "E-Mail an Kund:in senden")
def send_customer_email(session: Session, payload: dict, simulate: bool, cfg: dict) -> dict:
    ticket = _get(session, Ticket, payload["ticket_id"]) if payload.get("ticket_id") else None
    simulate = simulate or bool(ticket and ticket.is_simulated)
    to = payload.get("to") or (ticket.customer_email if ticket else "")
    subject = payload.get("subject") or (f"Re: {ticket.subject}" if ticket else "Deine Anfrage")
    body = payload.get("body") or (ticket.draft_reply if ticket else "")
    if not to or not body:
        raise ActionError("Empfänger oder Text fehlt")
    result = {"simulated": True, "to": to} if simulate else _wrap(lambda: mailer.send_email(session, to, subject, body))
    if ticket:
        ticket.status = "answered"
        ticket.thread = [*ticket.thread, {"from": "shop", "body": body, "at": utcnow().isoformat(),
                                          "simulated": simulate}]
        session.add(ticket)
        session.commit()
    return result


# ------------------------------------------------------------------ low risk
@register_action("email.order_confirmation", "low", "Bestellbestätigung senden")
def order_confirmation(session: Session, payload: dict, simulate: bool, cfg: dict) -> dict:
    order = _get(session, Order, payload["order_id"])
    items = session.exec(select(OrderItem).where(OrderItem.order_id == order.id)).all()
    days = (f"{order.delivery_days_min}–{order.delivery_days_max} Werktage (Angabe des Lieferanten, kein garantiertes "
            "Datum)") if order.delivery_days_max else "wird mit der Versandbestätigung mitgeteilt"
    body = (f"Vielen Dank für deine Bestellung {order.number}!\n\n"
            + "\n".join(f"- {i.quantity}× {i.title}: {i.unit_price * i.quantity:.2f} €" for i in items)
            + f"\n\nGesamt: {order.total:.2f} € (inkl. USt., sofern ausgewiesen)\nVoraussichtliche Lieferzeit: {days}\n\n"
            "Die Sendungsnummer erhältst du, sobald dein Paket unterwegs ist.\n\nDein Kundenservice")
    # Test orders (e.g. from a preview-shop checkout) never trigger a real email, whoever typed the address.
    simulate = simulate or order.payment_status == "simulated"
    result = {"simulated": True, "to": payload["to"]} if simulate else \
        _wrap(lambda: mailer.send_email(session, payload["to"], f"Bestellbestätigung {order.number}", body))
    order.confirmation_sent = True
    session.add(order)
    session.commit()
    result["preview"] = body[:400]
    return result


def export_package(post: ContentPost) -> Path:
    """Zip with video/image + caption for manual posting (TikTok etc.)."""
    import zipfile

    out = settings.media_dir / "exports" / f"post-{post.id}-{post.platform}.zip"
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w") as z:
        caption = post.caption + "\n\n" + " ".join(f"#{h}" for h in post.hashtags)
        z.writestr("caption.txt", caption)
        z.writestr("script.txt", f"Hook: {post.hook}\n\n" + "\n".join(
            f"{i + 1}. {s.get('visual', '')} | Text: {s.get('text_overlay', '')}" for i, s in enumerate(post.script)))
        if post.media_path:
            media = settings.media_dir / post.media_path.removeprefix("/media/")
            if media.exists():
                z.write(media, media.name)
    return out
