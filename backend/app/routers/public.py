"""Own storefront (server-rendered, mobile-first) and incoming webhooks. No API token here."""
from __future__ import annotations

import json
import re
from pathlib import Path

from fastapi import APIRouter, Body, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlmodel import Session, select

from ..config import settings
from ..db import get_session
from ..integrations import commerce
from ..integrations.registry import is_configured
from ..models import (
    Customer,
    Order,
    OrderItem,
    Review,
    Store,
    StoreProduct,
    Ticket,
    VisitEvent,
)
from ..security import get_secret
from ..services.actions import notify
from ..services.app_settings import get_app_settings
from ..services.orders import create_order, request_confirmation

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
LEGAL_PAGES = {"impressum": "Impressum", "privacy": "Datenschutz", "terms": "AGB", "withdrawal": "Widerrufsbelehrung",
               "shipping": "Versand & Lieferung"}


def _store(session: Session, slug: str) -> Store:
    s = session.exec(select(Store).where(Store.slug == slug)).first()
    if not s:
        raise HTTPException(404, "Shop nicht gefunden")
    return s


def _ctx(request: Request, session: Session, store: Store, **extra) -> dict:
    cfg = get_app_settings(session)
    products = session.exec(select(StoreProduct).where(StoreProduct.store_id == store.id,
                                                       StoreProduct.published == True)).all()  # noqa: E712
    return {"request": request, "store": store, "brand": store.brand, "pal": store.brand.get("palette", {}),
            "products": products, "categories": sorted({p.category for p in products if p.category}),
            "preview": not store.published, "simulation": cfg["simulation_mode"],
            "kleinunternehmer": cfg["business"]["kleinunternehmer"], "markets": cfg["markets"],
            "shipping_charged": cfg["pricing"]["shipping_charged"], "legal_pages": LEGAL_PAGES,
            "base": f"/store/{store.slug}", **extra}


def _render(name: str, ctx: dict) -> HTMLResponse:
    return templates.TemplateResponse(ctx["request"], name, ctx)


@router.get("/store/{slug}/", response_class=HTMLResponse)
def home(slug: str, request: Request, category: str = "", session: Session = Depends(get_session)):
    store = _store(session, slug)
    ctx = _ctx(request, session, store, active_category=category)
    if category:
        ctx["products"] = [p for p in ctx["products"] if p.category == category]
    return _render("store/home.html", ctx)


@router.get("/store/{slug}/p/{pslug}", response_class=HTMLResponse)
def product_page(slug: str, pslug: str, request: Request, session: Session = Depends(get_session)):
    store = _store(session, slug)
    sp = session.exec(select(StoreProduct).where(StoreProduct.store_id == store.id, StoreProduct.slug == pslug)).first()
    if not sp or not sp.published:
        raise HTTPException(404, "Produkt nicht gefunden")
    from ..models import Product

    p = session.get(Product, sp.product_id)
    reviews = session.exec(select(Review).where(Review.store_product_id == sp.id, Review.approved == True)).all()  # noqa: E712
    days = f"{p.shipping_days_min}–{p.shipping_days_max}" if p and p.shipping_days_max else None
    return _render("store/product.html", _ctx(request, session, store, sp=sp, reviews=reviews, delivery_days=days,
                                               avg=round(sum(r.rating for r in reviews) / len(reviews), 1) if reviews else None))


@router.get("/store/{slug}/cart", response_class=HTMLResponse)
def cart(slug: str, request: Request, session: Session = Depends(get_session)):
    store = _store(session, slug)
    return _render("store/cart.html", _ctx(request, session, store))


@router.get("/store/{slug}/page/{page}", response_class=HTMLResponse)
def page(slug: str, page: str, request: Request, session: Session = Depends(get_session)):
    store = _store(session, slug)
    if page == "faq":
        return _render("store/page.html", _ctx(request, session, store, title="FAQ", faq=store.faq))
    if page == "about":
        return _render("store/page.html", _ctx(request, session, store, title="Über uns", text=store.pages.get("about", "")))
    if page not in LEGAL_PAGES:
        raise HTTPException(404)
    return _render("store/page.html", _ctx(request, session, store, title=LEGAL_PAGES[page],
                                            text=store.legal.get(page, ""),
                                            draft=not store.legal_reviewed, notice=store.legal.get("notice", "")))


@router.get("/store/{slug}/track", response_class=HTMLResponse)
def track(slug: str, request: Request, number: str = "", email: str = "", session: Session = Depends(get_session)):
    store = _store(session, slug)
    result = None
    if number and email:
        o = session.exec(select(Order).where(Order.number == number.strip().upper(), Order.store_id == store.id)).first()
        cust = session.get(Customer, o.customer_id) if o and o.customer_id else None
        if o and cust and cust.email == email.strip().lower():
            result = o
        else:
            result = "notfound"
    return _render("store/track.html", _ctx(request, session, store, result=result, number=number, email=email))


@router.get("/store/{slug}/contact", response_class=HTMLResponse)
def contact_form(slug: str, request: Request, sent: bool = False, session: Session = Depends(get_session)):
    return _render("store/contact.html", _ctx(request, session, _store(session, slug), sent=sent))


@router.post("/store/{slug}/contact")
def contact(slug: str, name: str = Form(""), email: str = Form(...), order_number: str = Form(""),
            message: str = Form(...), website: str = Form(""), session: Session = Depends(get_session)):
    store = _store(session, slug)
    if website:  # honeypot
        return RedirectResponse(f"/store/{slug}/contact?sent=true", 303)
    if not EMAIL_RE.match(email) or len(message) > 5000:
        raise HTTPException(400, "Ungültige Eingabe")
    session.add(Ticket(customer_email=email.lower(), customer_name=name[:100], order_number=order_number[:30],
                       subject=f"Kontaktformular {store.name}", message=f"{message}\n\nBestellnummer: {order_number}",
                       channel="contact_form", is_simulated=get_app_settings(session)["simulation_mode"]))
    session.commit()
    notify(session, "Neue Kundenanfrage", f"{email} über Kontaktformular", link="/customers", source="storefront")
    return RedirectResponse(f"/store/{slug}/contact?sent=true", 303)


@router.get("/store/{slug}/thanks", response_class=HTMLResponse)
def thanks(slug: str, request: Request, order: str = "", session: Session = Depends(get_session)):
    store = _store(session, slug)
    o = session.exec(select(Order).where(Order.number == order, Order.store_id == store.id)).first()
    return _render("store/thanks.html", _ctx(request, session, store, order=o))


@router.get("/store/{slug}/review", response_class=HTMLResponse)
def review_form(slug: str, request: Request, order: str = "", sent: bool = False, session: Session = Depends(get_session)):
    store = _store(session, slug)
    return _render("store/review.html", _ctx(request, session, store, order_number=order, sent=sent))


@router.post("/store/{slug}/review")
def review(slug: str, order: str = Form(...), email: str = Form(...), rating: int = Form(...), text: str = Form(""),
           author: str = Form(""), session: Session = Depends(get_session)):
    """Only verified buyers with a delivered order may review. No incentives, no filtering by rating."""
    store = _store(session, slug)
    o = session.exec(select(Order).where(Order.number == order.strip().upper(), Order.store_id == store.id)).first()
    cust = session.get(Customer, o.customer_id) if o and o.customer_id else None
    if not o or not cust or cust.email != email.strip().lower() or o.status != "delivered" or not 1 <= rating <= 5:
        raise HTTPException(400, "Bewertung nur für zugestellte Bestellungen mit passender E-Mail möglich")
    item = session.exec(select(OrderItem).where(OrderItem.order_id == o.id)).first()
    if session.exec(select(Review).where(Review.order_id == o.id)).first():
        raise HTTPException(409, "Für diese Bestellung gibt es schon eine Bewertung")
    session.add(Review(store_product_id=item.store_product_id, order_id=o.id, rating=rating, text=text[:2000],
                       author=author[:60] or "Verifizierte:r Käufer:in", approved="http" not in text.lower(),
                       is_simulated=o.is_simulated))
    session.commit()
    return RedirectResponse(f"/store/{slug}/review?sent=true", 303)


# ------------------------------------------------------------------ storefront JSON API
@router.post("/store/{slug}/api/event")
def event(slug: str, body: dict = Body(...), session: Session = Depends(get_session)):
    store = _store(session, slug)
    utm = body.get("utm") or {}
    session.add(VisitEvent(store_id=store.id, event=str(body.get("event", "pageview"))[:20],
                           path=str(body.get("path", ""))[:200], entry=bool(body.get("entry")),
                           utm_source=str(utm.get("utm_source", ""))[:50], utm_medium=str(utm.get("utm_medium", ""))[:50],
                           utm_campaign=str(utm.get("utm_campaign", ""))[:80],
                           utm_content=str(utm.get("utm_content", ""))[:80],
                           is_simulated=get_app_settings(session)["simulation_mode"]))
    session.commit()
    return {"ok": True}


@router.post("/store/{slug}/api/checkout")
def checkout(slug: str, body: dict = Body(...), session: Session = Depends(get_session)):
    store = _store(session, slug)
    cfg = get_app_settings(session)
    cust = body.get("customer") or {}
    if not (body.get("accept_terms") and body.get("accept_privacy")):
        raise HTTPException(400, "Bitte AGB und Datenschutz bestätigen")
    if not EMAIL_RE.match(cust.get("email", "")) or not cust.get("name"):
        raise HTTPException(400, "Name und gültige E-Mail erforderlich")
    country = (cust.get("country") or "DE").upper()
    if country not in cfg["markets"]:
        raise HTTPException(400, f"Lieferung nach {country} wird nicht angeboten")
    addr = cust.get("address") or {}
    if not all(addr.get(k) for k in ("line1", "zip", "city")):
        raise HTTPException(400, "Lieferadresse unvollständig")
    lines = []
    for it in body.get("items", [])[:20]:
        sp = session.exec(select(StoreProduct).where(StoreProduct.store_id == store.id,
                                                     StoreProduct.slug == str(it.get("slug")))).first()
        qty = int(it.get("qty", 1))
        if sp and sp.published and 1 <= qty <= 10:
            lines.append((sp, qty))
    if not lines:
        raise HTTPException(400, "Warenkorb ist leer")
    simulated = cfg["simulation_mode"] or not store.published
    if not simulated and not is_configured(session, "stripe"):
        raise HTTPException(503, "Keine Zahlungsart eingerichtet")
    order = create_order(session, store, lines, {**cust, "email": cust["email"].lower(), "country": country,
                                                 "language": store.language},
                         channel="own", payment_status="simulated" if simulated else "pending",
                         is_simulated=simulated, utm=body.get("utm") or {})
    session.add(VisitEvent(store_id=store.id, event="checkout_start", is_simulated=simulated))
    session.commit()
    if simulated:
        request_confirmation(session, order, requested_by="storefront")
        session.add(VisitEvent(store_id=store.id, event="purchase", is_simulated=True))
        session.commit()
        return {"redirect": f"/store/{slug}/thanks?order={order.number}", "simulated": True}
    base = settings.public_base_url.rstrip("/")
    stripe = commerce.stripe_checkout_session(
        session, order.number,
        [{"name": sp.title, "unit_amount_gross": sp.price, "quantity": q} for sp, q in lines]
        + ([{"name": "Versand", "unit_amount_gross": order.shipping_charged, "quantity": 1}]
           if order.shipping_charged else []),
        store.currency, cust["email"], f"{base}/store/{slug}/thanks?order={order.number}", f"{base}/store/{slug}/cart")
    order.payment_provider, order.payment_ref = "stripe", stripe["id"]
    session.add(order)
    session.commit()
    return {"redirect": stripe["url"]}


# ------------------------------------------------------------------ webhooks
@router.post("/webhooks/stripe")
async def stripe_webhook(request: Request, session: Session = Depends(get_session)):
    payload = await request.body()
    secret = get_secret(session, "stripe_webhook_secret")
    if not secret or not commerce.stripe_verify_webhook(payload, request.headers.get("stripe-signature", ""), secret):
        raise HTTPException(400, "Ungültige Signatur")
    event_ = json.loads(payload)
    if event_.get("type") == "checkout.session.completed":
        obj = event_["data"]["object"]
        number = (obj.get("metadata") or {}).get("order_number")
        o = session.exec(select(Order).where(Order.number == number)).first()
        if o and obj.get("payment_status") == "paid":
            o.payment_status, o.payment_ref = "paid", obj.get("payment_intent") or o.payment_ref
            session.add(o)
            session.commit()
            session.add(VisitEvent(store_id=o.store_id, event="purchase"))
            session.commit()
            request_confirmation(session, o, requested_by="stripe")
    return {"received": True}


def _import_external(session: Session, channel: str, number: str, external_id: str, email: str, name: str,
                     country: str, address: dict, lines_raw: list[tuple[str, int]], paid: bool) -> JSONResponse:
    if session.exec(select(Order).where(Order.channel == channel, Order.external_id == external_id)).first():
        return JSONResponse({"duplicate": True})
    lines, unmatched = [], []
    for ext_pid, qty in lines_raw:
        sp = next((s for s in session.exec(select(StoreProduct).where(StoreProduct.external_id != "")).all()
                   if s.external_id == ext_pid or s.external_id.endswith(f"/{ext_pid}")), None)
        (lines.append((sp, qty)) if sp else unmatched.append(ext_pid))
    if not lines:
        notify(session, f"{channel}-Bestellung ohne zugeordnete Produkte", f"Bestellung {number}: bitte manuell prüfen",
               "warning", "/orders", channel)
        return JSONResponse({"imported": False, "unmatched": unmatched})
    store = session.get(Store, lines[0][0].store_id)
    o = create_order(session, store, lines, {"email": email or f"unbekannt-{external_id}@invalid", "name": name,
                                             "country": country, "address": address},
                     channel=channel, payment_status="paid" if paid else "pending", external_id=external_id,
                     number=f"{channel[:2].upper()}-{number}")
    if unmatched:
        notify(session, f"{o.number}: nicht alle Positionen zugeordnet", ", ".join(unmatched), "warning", "/orders")
    return JSONResponse({"imported": True, "order": o.number})


@router.post("/webhooks/shopify/orders")
async def shopify_orders(request: Request, session: Session = Depends(get_session)):
    body = await request.body()
    secret = get_secret(session, "shopify_webhook_secret")
    if not secret or not commerce.shopify_verify_webhook(body, request.headers.get("x-shopify-hmac-sha256", ""), secret):
        raise HTTPException(401, "Ungültige Signatur")
    d = json.loads(body)
    ship = d.get("shipping_address") or {}
    return _import_external(session, "shopify", str(d.get("order_number") or d.get("id")), str(d.get("id")),
                            d.get("email", ""), ship.get("name", ""), ship.get("country_code", "DE"),
                            {"line1": ship.get("address1", ""), "line2": ship.get("address2", ""),
                             "city": ship.get("city", ""), "zip": ship.get("zip", ""), "phone": ship.get("phone", "")},
                            [(str(li.get("product_id")), int(li.get("quantity", 1))) for li in d.get("line_items", [])],
                            d.get("financial_status") == "paid")


@router.post("/webhooks/woocommerce/orders")
async def woo_orders(request: Request, session: Session = Depends(get_session)):
    body = await request.body()
    secret = get_secret(session, "woocommerce_webhook_secret")
    if not secret or not commerce.woo_verify_webhook(body, request.headers.get("x-wc-webhook-signature", ""), secret):
        raise HTTPException(401, "Ungültige Signatur")
    d = json.loads(body)
    b, s = d.get("billing") or {}, d.get("shipping") or {}
    return _import_external(session, "woocommerce", str(d.get("number") or d.get("id")), str(d.get("id")),
                            b.get("email", ""), f"{s.get('first_name', '')} {s.get('last_name', '')}".strip(),
                            s.get("country") or b.get("country", "DE"),
                            {"line1": s.get("address_1", ""), "line2": s.get("address_2", ""), "city": s.get("city", ""),
                             "zip": s.get("postcode", ""), "phone": b.get("phone", "")},
                            [(str(li.get("product_id")), int(li.get("quantity", 1))) for li in d.get("line_items", [])],
                            d.get("status") in ("processing", "completed"))
