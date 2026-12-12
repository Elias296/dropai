"""Products, trends, suppliers, stores, marketing, orders, customers, tickets, finance."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Body, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlmodel import Session, func, select

from ..agents.base import REGISTRY, AgentContext
from ..agents.research import enrich
from ..db import get_session
from ..models import (
    Action,
    AgentRun,
    ContentPost,
    Customer,
    Expense,
    Issue,
    Order,
    OrderItem,
    PriceHistory,
    Product,
    ReturnRequest,
    Store,
    StoreProduct,
    Supplier,
    SupplierOffer,
    Ticket,
    Trend,
    VisitEvent,
    utcnow,
)
from ..services import finance
from ..services.actions import request_action
from ..services.app_settings import get_app_settings
from ..services.compliance import check_marketing_text
from ..services.executors import export_package
from ..services.orders import create_order, request_confirmation, request_forward
from .core import get_or_404

router = APIRouter(prefix="/api")


def _ctx(session: Session, agent: str = "research") -> AgentContext:
    run = AgentRun(agent=agent, task="inline", trigger="manual")
    return AgentContext(session, REGISTRY[agent], run, "manual")


# ================================================================== products
@router.get("/products")
def products(status: str = "", q: str = "", session: Session = Depends(get_session)):
    query = select(Product).order_by(Product.score.desc().nulls_last(), Product.created_at.desc())
    if status:
        query = query.where(Product.status == status)
    if q:
        query = query.where(Product.title.contains(q))
    return session.exec(query).all()


@router.get("/products/{pid}")
def product(pid: int, session: Session = Depends(get_session)):
    p = get_or_404(session, Product, pid)
    offers = session.exec(select(SupplierOffer).where(SupplierOffer.product_id == pid)).all()
    hist = session.exec(select(PriceHistory).where(PriceHistory.offer_id.in_([o.id for o in offers]))
                        .order_by(PriceHistory.checked_at)).all() if offers else []
    cfg = get_app_settings(session)
    calc = None
    if p.purchase_price is not None and p.shipping_cost is not None:
        price = p.target_price or (min(p.market_price, finance.suggested_price(p.purchase_price, p.shipping_cost, cfg))
                                   if p.market_price else finance.suggested_price(p.purchase_price, p.shipping_cost, cfg))
        calc = finance.unit_economics(price, p.purchase_price, p.shipping_cost, cfg)
    suppliers = {s.id: s.name for s in session.exec(select(Supplier)).all()}
    return {"product": p, "offers": [{**o.model_dump(), "supplier": suppliers.get(o.supplier_id, o.platform)} for o in offers],
            "price_history": hist, "unit_economics": calc}


@router.post("/products")
def create_product(body: dict = Body(...), session: Session = Depends(get_session)):
    """Manual product (e.g. from a supplier without API). Prices in EUR."""
    if not body.get("title"):
        raise HTTPException(400, "Titel fehlt")
    fields = {k: body.get(k) for k in ("title", "keyword", "category", "description", "source_url", "image_url",
                                         "purchase_price", "shipping_cost", "shipping_days_min", "shipping_days_max",
                                         "target_price", "market_price", "market_price_source", "supplier_rating")
              if body.get(k) not in (None, "")}
    p = Product(source="manual", is_simulated=False, **fields)
    if p.image_url:
        p.images = [p.image_url]
    session.add(p)
    session.commit()
    session.refresh(p)
    if p.purchase_price is not None:
        sup_name = body.get("supplier_name") or "Manueller Lieferant"
        sup = session.exec(select(Supplier).where(Supplier.name == sup_name)).first() or Supplier(name=sup_name)
        session.add(sup)
        session.commit()
        session.refresh(sup)
        session.add(SupplierOffer(product_id=p.id, supplier_id=sup.id, platform="manual", title=p.title,
                                  price=p.purchase_price, shipping_cost=p.shipping_cost, url=p.source_url,
                                  shipping_days_min=p.shipping_days_min, shipping_days_max=p.shipping_days_max,
                                  active=True, last_checked=utcnow()))
        session.commit()
    return enrich(_ctx(session), p)


EDITABLE = {"status", "target_price", "sample_tested", "supplier_rating", "notes", "market_price", "market_price_source",
            "keyword", "category", "title", "purchase_price", "shipping_cost", "shipping_days_min", "shipping_days_max"}


@router.patch("/products/{pid}")
def patch_product(pid: int, body: dict = Body(...), session: Session = Depends(get_session)):
    p = get_or_404(session, Product, pid)
    if body.get("status") in ("approved", "listed") and p.status == "blocked":
        raise HTTPException(409, "Gesperrtes Produkt – erst Compliance-Ausnahme begründen")
    if "override_reason" in body:
        reason = str(body["override_reason"]).strip()
        if len(reason) < 15:
            raise HTTPException(400, "Bitte die Ausnahme nachvollziehbar begründen (min. 15 Zeichen)")
        p.compliance = {**p.compliance, "override_reason": reason, "override_at": utcnow().isoformat()}
    for k, v in body.items():
        if k in EDITABLE:
            setattr(p, k, v)
    session.add(p)
    session.commit()
    return enrich(_ctx(session), p)


@router.post("/products/{pid}/rescore")
def rescore(pid: int, session: Session = Depends(get_session)):
    return enrich(_ctx(session), get_or_404(session, Product, pid))


@router.delete("/products/{pid}")
def delete_product(pid: int, session: Session = Depends(get_session)):
    p = get_or_404(session, Product, pid)
    if session.exec(select(OrderItem).where(OrderItem.product_id == pid)).first():
        p.status = "rejected"
        session.add(p)
        session.commit()
        return {"archived": True}
    offers = session.exec(select(SupplierOffer).where(SupplierOffer.product_id == pid)).all()
    for ph in session.exec(select(PriceHistory).where(PriceHistory.offer_id.in_([o.id for o in offers]))).all():
        session.delete(ph)
    for o in offers:
        session.delete(o)
    for sp in session.exec(select(StoreProduct).where(StoreProduct.product_id == pid)).all():
        session.delete(sp)
    for cp in session.exec(select(ContentPost).where(ContentPost.product_id == pid)).all():
        session.delete(cp)
    session.delete(p)
    session.commit()
    return {"deleted": True}


@router.post("/calc/unit-economics")
def calc(body: dict = Body(...), session: Session = Depends(get_session)):
    cfg = get_app_settings(session)
    return finance.unit_economics(float(body["price"]), float(body["purchase"]), float(body.get("shipping") or 0), cfg,
                                  body.get("country", "DE"),
                                  float(body["ad_cost"]) if body.get("ad_cost") not in (None, "") else None)


# ================================================================== trends
@router.get("/trends")
def trends(geo: str = "", relevant: bool = False, session: Session = Depends(get_session)):
    q = select(Trend).order_by(Trend.fetched_at.desc(), Trend.id)
    if geo:
        q = q.where(Trend.geo == geo.upper())
    if relevant:
        q = q.where(Trend.commerce_relevant == True)  # noqa: E712
    rising = []
    for p in session.exec(select(Product).where(Product.status.in_(["candidate", "approved", "listed"]))).all():
        wiki = (p.signals or {}).get("wikipedia") or {}
        gt = (p.signals or {}).get("google_trends_match")
        if (wiki.get("trend_pct") or 0) > 10 or gt:
            rising.append({"id": p.id, "title": p.title, "score": p.score, "trend_pct": wiki.get("trend_pct"),
                           "yoy_pct": wiki.get("yoy_pct"), "google_trend": gt, "monthly": wiki.get("monthly", []),
                           "article": wiki.get("article"), "article_url": wiki.get("source_url"),
                           "is_simulated": p.is_simulated, "image_url": p.image_url})
    rising.sort(key=lambda r: -(r["trend_pct"] or 0))
    return {"trends": session.exec(q.limit(300)).all(), "rising_products": rising}


# ================================================================== suppliers
@router.get("/suppliers")
def suppliers(session: Session = Depends(get_session)):
    out = []
    for s in session.exec(select(Supplier)).all():
        offers = session.exec(select(SupplierOffer).where(SupplierOffer.supplier_id == s.id)).all()
        out.append({**s.model_dump(), "offers": len(offers), "active_offers": sum(o.active for o in offers)})
    offers = session.exec(select(SupplierOffer).order_by(SupplierOffer.product_id)).all()
    titles = {p.id: p.title for p in session.exec(select(Product)).all()}
    names = {s.id: s.name for s in session.exec(select(Supplier)).all()}
    return {"suppliers": out, "offers": [{**o.model_dump(), "product_title": titles.get(o.product_id, ""),
                                           "supplier": names.get(o.supplier_id, o.platform)} for o in offers]}


@router.post("/offers")
def add_offer(body: dict = Body(...), session: Session = Depends(get_session)):
    get_or_404(session, Product, int(body["product_id"]))
    name = body.get("supplier_name") or "Manueller Lieferant"
    sup = session.exec(select(Supplier).where(Supplier.name == name)).first()
    if not sup:
        sup = Supplier(name=name, platform="manual", country=body.get("country", ""))
        session.add(sup)
        session.commit()
        session.refresh(sup)
    o = SupplierOffer(product_id=int(body["product_id"]), supplier_id=sup.id, platform="manual",
                      title=body.get("title", ""), price=body.get("price"), shipping_cost=body.get("shipping_cost"),
                      shipping_days_min=body.get("shipping_days_min"), shipping_days_max=body.get("shipping_days_max"),
                      url=body.get("url", ""), stock=body.get("stock"), last_checked=utcnow())
    session.add(o)
    session.commit()
    session.refresh(o)
    return o


@router.post("/offers/{oid}/activate")
def activate_offer(oid: int, session: Session = Depends(get_session)):
    o = get_or_404(session, SupplierOffer, oid)
    p = session.get(Product, o.product_id)
    return request_action(session, "supplier.switch", f"Lieferant für „{p.title[:40]}“ wechseln",
                          {"offer_id": o.id, "product_id": p.id}, requested_by="user")


@router.get("/issues")
def issues(status: str = "open", session: Session = Depends(get_session)):
    q = select(Issue).order_by(Issue.created_at.desc())
    if status:
        q = q.where(Issue.status == status)
    return session.exec(q).all()


@router.patch("/issues/{iid}")
def patch_issue(iid: int, body: dict = Body(...), session: Session = Depends(get_session)):
    i = get_or_404(session, Issue, iid)
    i.status = body.get("status", i.status)
    session.add(i)
    session.commit()
    return i


# ================================================================== stores
@router.get("/stores")
def stores(session: Session = Depends(get_session)):
    out = []
    for s in session.exec(select(Store)).all():
        n = session.exec(select(func.count()).select_from(StoreProduct).where(StoreProduct.store_id == s.id)).one()
        out.append({**s.model_dump(), "product_count": n})
    return out


@router.get("/stores/{sid}")
def store(sid: int, session: Session = Depends(get_session)):
    s = get_or_404(session, Store, sid)
    prods = session.exec(select(StoreProduct).where(StoreProduct.store_id == sid)).all()
    since = utcnow() - timedelta(days=30)
    visits = session.exec(select(func.count()).select_from(VisitEvent).where(
        VisitEvent.store_id == sid, VisitEvent.entry == True, VisitEvent.created_at >= since)).one()  # noqa: E712
    return {"store": s, "products": prods, "visits_30d": visits}


STORE_FIELDS = {"name", "niche", "language", "currency", "brand", "pages", "faq", "legal", "platform"}


@router.patch("/stores/{sid}")
def patch_store(sid: int, body: dict = Body(...), session: Session = Depends(get_session)):
    s = get_or_404(session, Store, sid)
    for k, v in body.items():
        if k in STORE_FIELDS:
            setattr(s, k, v)
    if "legal" in body and s.legal_reviewed:  # editing reviewed texts resets the review
        s.legal_reviewed, s.published = False, False
    if "legal_reviewed" in body:
        s.legal_reviewed = bool(body["legal_reviewed"])
        s.legal_reviewed_at = utcnow() if s.legal_reviewed else None
        if not s.legal_reviewed:
            s.published = False
    session.add(s)
    session.commit()
    session.refresh(s)
    return s


@router.post("/stores/{sid}/publish")
def publish_store(sid: int, session: Session = Depends(get_session)):
    s = get_or_404(session, Store, sid)
    if not s.legal_reviewed:
        raise HTTPException(409, "Rechtstexte zuerst prüfen lassen und als geprüft markieren")
    return request_action(session, "store.publish", f"Shop „{s.name}“ veröffentlichen", {"store_id": s.id})


@router.patch("/store-products/{spid}")
def patch_store_product(spid: int, body: dict = Body(...), session: Session = Depends(get_session)):
    sp = get_or_404(session, StoreProduct, spid)
    for k in ("title", "description", "bullets", "price", "category", "seo_title", "seo_description", "published",
              "images"):
        if k in body:
            setattr(sp, k, body[k])
    session.add(sp)
    session.commit()
    session.refresh(sp)
    return {**sp.model_dump(), "compliance": check_marketing_text(f"{sp.title} {sp.description} {' '.join(sp.bullets)}")}


@router.delete("/store-products/{spid}")
def delete_store_product(spid: int, session: Session = Depends(get_session)):
    sp = get_or_404(session, StoreProduct, spid)
    sp.published = False
    session.add(sp)
    session.commit()
    return {"unpublished": True}


# ================================================================== marketing
@router.get("/posts")
def posts(campaign: str = "", platform: str = "", session: Session = Depends(get_session)):
    q = select(ContentPost).order_by(ContentPost.scheduled_for)
    if campaign:
        q = q.where(ContentPost.campaign == campaign)
    if platform:
        q = q.where(ContentPost.platform == platform)
    titles = {p.id: p.title for p in session.exec(select(Product)).all()}
    rows = session.exec(q).all()
    changed = False
    for p in rows:
        # Re-check unpublished copy so improved rules apply to drafts that already exist.
        if p.status in ("draft", "failed"):
            fresh = check_marketing_text(_post_text(p))
            if fresh != p.compliance:
                p.compliance, changed = fresh, True
                session.add(p)
    if changed:
        session.commit()
    return [{**p.model_dump(), "product_title": titles.get(p.product_id, "")} for p in rows]


def _post_text(post: ContentPost) -> str:
    return f"{post.hook} {post.caption} " + " ".join(s.get("text_overlay", "") for s in post.script if isinstance(s, dict))


@router.patch("/posts/{post_id}")
def patch_post(post_id: int, body: dict = Body(...), session: Session = Depends(get_session)):
    post = get_or_404(session, ContentPost, post_id)
    for k in ("hook", "caption", "hashtags", "script", "status"):
        if k in body:
            setattr(post, k, body[k])
    if "scheduled_for" in body and body["scheduled_for"]:
        when = datetime.fromisoformat(body["scheduled_for"].replace("Z", "+00:00"))
        post.scheduled_for = when if when.tzinfo else when.replace(tzinfo=timezone.utc)
    if "metrics" in body:
        post.metrics = {k: v for k, v in body["metrics"].items() if v not in ("", None)}
        post.metrics_source = "manuell eingetragen"
    post.compliance = check_marketing_text(_post_text(post))
    session.add(post)
    session.commit()
    session.refresh(post)
    return post


@router.post("/posts/{post_id}/publish")
def publish_post(post_id: int, compliance_ack: bool = Body(False, embed=True), session: Session = Depends(get_session)):
    post = get_or_404(session, ContentPost, post_id)
    post.status = "awaiting_approval"
    session.add(post)
    session.commit()
    return request_action(session, "social.publish", f"{post.platform}: {post.hook[:50]}",
                          {"post_id": post.id, "compliance_ack": compliance_ack})


@router.get("/posts/{post_id}/export")
def export_post(post_id: int, session: Session = Depends(get_session)):
    post = get_or_404(session, ContentPost, post_id)
    path = export_package(post)
    return FileResponse(path, filename=path.name, media_type="application/zip")


@router.delete("/posts/{post_id}")
def delete_post(post_id: int, session: Session = Depends(get_session)):
    session.delete(get_or_404(session, ContentPost, post_id))
    session.commit()
    return {"deleted": True}


# ================================================================== orders
@router.get("/orders")
def orders(status: str = "", session: Session = Depends(get_session)):
    cfg = get_app_settings(session)
    q = select(Order).order_by(Order.created_at.desc()).limit(500)
    if status:
        q = q.where(Order.status == status)
    if not cfg["simulation_mode"]:
        q = q.where(Order.is_simulated == False)  # noqa: E712
    custs = {c.id: c for c in session.exec(select(Customer)).all()}
    return [{**o.model_dump(), "customer_name": custs[o.customer_id].name if o.customer_id in custs else "",
             "customer_email": custs[o.customer_id].email if o.customer_id in custs else ""}
            for o in session.exec(q).all()]


@router.get("/orders/{oid}")
def order(oid: int, session: Session = Depends(get_session)):
    o = get_or_404(session, Order, oid)
    items = session.exec(select(OrderItem).where(OrderItem.order_id == oid)).all()
    acts = [a for a in session.exec(select(Action).order_by(Action.created_at.desc()).limit(500)).all()
            if a.payload.get("order_id") == oid]
    returns = session.exec(select(ReturnRequest).where(ReturnRequest.order_id == oid)).all()
    cust = session.get(Customer, o.customer_id) if o.customer_id else None
    issues = session.exec(select(Issue).where(Issue.entity_type == "order", Issue.entity_id == oid)).all()
    return {"order": o, "items": items, "actions": acts, "returns": returns, "customer": cust, "issues": issues}


@router.post("/orders")
def manual_order(body: dict = Body(...), session: Session = Depends(get_session)):
    """Manual order entry, e.g. from a marketplace without integration."""
    cfg = get_app_settings(session)
    store = session.get(Store, int(body["store_id"])) if body.get("store_id") else None
    lines = [(get_or_404(session, StoreProduct, int(li["store_product_id"])), int(li.get("quantity", 1)))
             for li in body.get("items", [])]
    if not lines:
        raise HTTPException(400, "Keine Positionen")
    o = create_order(session, store, lines, body["customer"], channel=body.get("channel", "manual"),
                     payment_status=body.get("payment_status", "pending"), is_simulated=cfg["simulation_mode"])
    request_confirmation(session, o, requested_by="user")
    return o


@router.post("/orders/{oid}/forward")
def forward(oid: int, session: Session = Depends(get_session)):
    return request_forward(session, get_or_404(session, Order, oid))


@router.post("/orders/{oid}/refund")
def refund(oid: int, amount: float | None = Body(None, embed=True), session: Session = Depends(get_session)):
    o = get_or_404(session, Order, oid)
    amt = amount or round(o.total - o.refunded_amount, 2)
    return request_action(session, "payment.refund", f"Erstattung {amt:.2f} € für {o.number}",
                          {"order_id": o.id, "amount": amt}, description="Geldbewegung an Kund:in")


@router.post("/orders/{oid}/update")
def update_order(oid: int, body: dict = Body(...), session: Session = Depends(get_session)):
    """Manual state changes by the user (tracking number, paid, shipped, delivered, cancelled)."""
    o = get_or_404(session, Order, oid)
    if body.get("tracking_number"):
        o.tracking_number, o.carrier = body["tracking_number"], body.get("carrier", o.carrier)
        if o.status in ("new", "forwarded"):
            o.status, o.shipped_at = "shipped", utcnow()
    if body.get("payment_status") in ("paid", "pending"):
        o.payment_status = body["payment_status"]
    status = body.get("status")
    if status in ("shipped", "delivered", "cancelled", "returned"):
        o.status = status
        if status == "shipped":
            o.shipped_at = o.shipped_at or utcnow()
        if status == "delivered":
            o.delivered_at = utcnow()
    session.add(o)
    session.commit()
    session.refresh(o)
    return o


@router.get("/returns")
def returns(session: Session = Depends(get_session)):
    nums = {o.id: o.number for o in session.exec(select(Order)).all()}
    return [{**r.model_dump(), "order_number": nums.get(r.order_id, "")}
            for r in session.exec(select(ReturnRequest).order_by(ReturnRequest.created_at.desc())).all()]


@router.post("/returns")
def create_return(body: dict = Body(...), session: Session = Depends(get_session)):
    o = get_or_404(session, Order, int(body["order_id"]))
    r = ReturnRequest(order_id=o.id, reason=body.get("reason", ""), is_simulated=o.is_simulated)
    session.add(r)
    session.commit()
    session.refresh(r)
    return r


@router.patch("/returns/{rid}")
def patch_return(rid: int, body: dict = Body(...), session: Session = Depends(get_session)):
    r = get_or_404(session, ReturnRequest, rid)
    for k in ("status", "refund_amount", "return_shipping_cost"):
        if k in body:
            setattr(r, k, body[k])
    session.add(r)
    session.commit()
    if body.get("status") == "received" and body.get("request_refund"):
        o = session.get(Order, r.order_id)
        request_action(session, "payment.refund", f"Erstattung Retoure #{r.id} ({o.number})",
                       {"order_id": o.id, "amount": r.refund_amount or o.total}, requested_by="user")
    return r


# ================================================================== customers & tickets
@router.get("/customers")
def customers(session: Session = Depends(get_session)):
    cfg = get_app_settings(session)
    q = select(Customer).order_by(Customer.created_at.desc())
    if not cfg["simulation_mode"]:
        q = q.where(Customer.is_simulated == False)  # noqa: E712
    out = []
    for c in session.exec(q).all():
        orders_ = session.exec(select(Order).where(Order.customer_id == c.id)).all()
        out.append({**c.model_dump(), "orders": len(orders_), "revenue": round(sum(o.total for o in orders_), 2)})
    return out


@router.delete("/customers/{cid}")
def anonymize_customer(cid: int, session: Session = Depends(get_session)):
    """GDPR erasure: anonymise personal data, keep order amounts for bookkeeping (§147 AO)."""
    c = get_or_404(session, Customer, cid)
    original_email = c.email
    c.email, c.name = f"geloescht-{c.id}@anonym.invalid", "Gelöscht"
    for o in session.exec(select(Order).where(Order.customer_id == cid)).all():
        o.shipping_address = {"anonymised": True}
        session.add(o)
    for t in session.exec(select(Ticket).where(Ticket.customer_email == original_email)).all():
        t.customer_email, t.customer_name, t.message = c.email, c.name, "[gelöscht]"
        t.thread, t.draft_reply = [], ""
        session.add(t)
    session.add(c)
    session.commit()
    return {"anonymised": True, "note": "Rechnungsrelevante Beträge bleiben für Aufbewahrungsfristen erhalten."}


@router.get("/tickets")
def tickets(session: Session = Depends(get_session)):
    cfg = get_app_settings(session)
    q = select(Ticket).order_by(Ticket.created_at.desc())
    if not cfg["simulation_mode"]:
        q = q.where(Ticket.is_simulated == False)  # noqa: E712
    return session.exec(q).all()


@router.post("/tickets")
def create_ticket(body: dict = Body(...), session: Session = Depends(get_session)):
    t = Ticket(customer_email=body.get("customer_email", ""), customer_name=body.get("customer_name", ""),
               subject=body.get("subject", ""), message=body.get("message", ""), channel="manual",
               is_simulated=get_app_settings(session)["simulation_mode"])
    session.add(t)
    session.commit()
    session.refresh(t)
    return t


@router.patch("/tickets/{tid}")
def patch_ticket(tid: int, body: dict = Body(...), session: Session = Depends(get_session)):
    t = get_or_404(session, Ticket, tid)
    for k in ("draft_reply", "status"):
        if k in body:
            setattr(t, k, body[k])
    session.add(t)
    session.commit()
    session.refresh(t)
    return t


@router.post("/tickets/{tid}/send")
def send_ticket(tid: int, session: Session = Depends(get_session)):
    t = get_or_404(session, Ticket, tid)
    if not t.draft_reply:
        raise HTTPException(400, "Kein Antwortentwurf")
    t.status = "awaiting_approval"
    session.add(t)
    session.commit()
    return request_action(session, "email.send_customer", f"Antwort an {t.customer_email}", {"ticket_id": t.id},
                          requested_by="user")


# ================================================================== finance
@router.get("/finance")
def finance_summary(days: int = 30, session: Session = Depends(get_session)):
    return {"pnl": finance.profit_and_loss(session, days=days), "budget": finance.budget_status(session),
            "products": finance.product_profitability(session), "series": finance.daily_series(session, days),
            "refund_rate": _refund_rate(session, days)}


def _refund_rate(session: Session, days: int):
    cfg = get_app_settings(session)
    q = select(Order).where(Order.created_at >= utcnow() - timedelta(days=days))
    if not cfg["simulation_mode"]:
        q = q.where(Order.is_simulated == False)  # noqa: E712
    orders_ = session.exec(q).all()
    refunded = sum(1 for o in orders_ if o.refunded_amount > 0)
    return round(refunded / len(orders_) * 100, 1) if orders_ else None


@router.get("/expenses")
def expenses(session: Session = Depends(get_session)):
    cfg = get_app_settings(session)
    q = select(Expense).order_by(Expense.date.desc())
    if not cfg["simulation_mode"]:
        q = q.where(Expense.is_simulated == False)  # noqa: E712
    return session.exec(q).all()


@router.post("/expenses")
def add_expense(body: dict = Body(...), session: Session = Depends(get_session)):
    when = datetime.fromisoformat(body["date"].replace("Z", "+00:00")) if body.get("date") else utcnow()
    # Expenses the user types in are real money, even while the rest of the app runs in simulation.
    e = Expense(category=body.get("category", "other"), amount=float(body["amount"]),
                description=body.get("description", ""),
                date=when if when.tzinfo else when.replace(tzinfo=timezone.utc),
                is_simulated=bool(body.get("is_simulated", False)))
    session.add(e)
    session.commit()
    session.refresh(e)
    budget = finance.budget_status(session)
    if budget["level"] != "ok":
        from ..services.actions import notify

        notify(session, "Budget-Warnung", f"{budget['spent']:.2f} € von {budget['budget']:.2f} € ausgegeben, "
                                          f"Prognose {budget['projected']:.2f} €", budget["level"], "/finance", "finance")
    return e


@router.delete("/expenses/{eid}")
def delete_expense(eid: int, session: Session = Depends(get_session)):
    session.delete(get_or_404(session, Expense, eid))
    session.commit()
    return {"deleted": True}


