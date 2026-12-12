"""Order intake, problem detection and tracking."""
from __future__ import annotations

import random
from datetime import timedelta

from sqlmodel import Session, select

from ..models import (
    Customer,
    Issue,
    Order,
    OrderItem,
    Product,
    ReturnRequest,
    Store,
    StoreProduct,
    utcnow,
)
from .actions import notify, request_action
from .app_settings import get_app_settings


def next_order_number(session: Session) -> str:
    prefix = "DA-" + utcnow().strftime("%y%m%d")
    while True:
        num = f"{prefix}-{random.randint(1000, 9999)}"
        if not session.exec(select(Order).where(Order.number == num)).first():
            return num


def upsert_customer(session: Session, email: str, name: str, country: str, language: str,
                    is_simulated: bool = False) -> Customer:
    cust = session.exec(select(Customer).where(Customer.email == email.lower())).first()
    if not cust:
        cust = Customer(email=email.lower(), name=name, country=country, language=language, is_simulated=is_simulated)
        session.add(cust)
        session.commit()
        session.refresh(cust)
    return cust


def create_order(session: Session, store: Store | None, lines: list[tuple[StoreProduct, int]], customer: dict,
                 channel: str = "own", payment_status: str = "pending", is_simulated: bool = False,
                 utm: dict | None = None, external_id: str = "", number: str | None = None,
                 notify_user: bool = True) -> Order:
    cfg = get_app_settings(session)
    country = (customer.get("country") or "DE").upper()
    vat_rate = 0.0 if cfg["business"]["kleinunternehmer"] else float(cfg["vat"].get(country, 19.0))
    cust = upsert_customer(session, customer["email"], customer.get("name", ""), country,
                           customer.get("language", "de"), is_simulated)
    order = Order(number=number or next_order_number(session), store_id=store.id if store else None,
                  customer_id=cust.id, channel=channel, payment_status=payment_status, country=country,
                  vat_rate=vat_rate, shipping_address=customer.get("address", {}), utm=utm or {},
                  is_simulated=is_simulated, external_id=external_id)
    session.add(order)
    session.commit()
    session.refresh(order)

    subtotal = cost = ship = 0.0
    dmin, dmax = [], []
    for sp, qty in lines:
        product = session.get(Product, sp.product_id)
        unit_cost = (product.purchase_price or 0.0) if product else 0.0
        session.add(OrderItem(order_id=order.id, product_id=sp.product_id, store_product_id=sp.id, title=sp.title,
                              quantity=qty, unit_price=sp.price, unit_cost=unit_cost))
        subtotal += sp.price * qty
        cost += unit_cost * qty
        if product:
            ship += product.shipping_cost or 0.0
            if product.shipping_days_min:
                dmin.append(product.shipping_days_min)
            if product.shipping_days_max:
                dmax.append(product.shipping_days_max)
    shipping_charged = cfg["pricing"]["shipping_charged"]
    order.subtotal = round(subtotal, 2)
    order.shipping_charged = shipping_charged
    order.total = round(subtotal + shipping_charged, 2)
    order.supplier_cost = round(cost, 2)
    order.supplier_shipping_cost = round(ship, 2)
    order.payment_fee = round(order.total * cfg["fees"]["payment_pct"] / 100 + cfg["fees"]["payment_fixed"], 2)
    order.platform_fee = round(order.total * cfg["fees"]["platform_pct"] / 100, 2)
    order.delivery_days_min = max(dmin) if dmin else None
    order.delivery_days_max = max(dmax) if dmax else None
    session.add(order)
    session.commit()
    session.refresh(order)
    if notify_user:
        notify(session, f"Neue Bestellung {order.number}", f"{order.total:.2f} € · {channel}", link="/orders",
               source="orders")
    return order


def order_facts(session: Session, order: Order) -> dict:
    items = session.exec(select(OrderItem).where(OrderItem.order_id == order.id)).all()
    days = f"{order.delivery_days_min}–{order.delivery_days_max}" if order.delivery_days_max else None
    return {"number": order.number, "status": order.status, "payment_status": order.payment_status,
            "items": [f"{i.quantity}× {i.title}" for i in items], "total": order.total,
            "tracking_number": order.tracking_number, "carrier": order.carrier,
            "tracking_status": order.tracking_status, "delivery_days": days,
            "ordered_at": order.created_at.date().isoformat()}


def request_confirmation(session: Session, order: Order, requested_by: str = "orders") -> None:
    cust = session.get(Customer, order.customer_id) if order.customer_id else None
    if not cust or order.confirmation_sent:
        return
    request_action(session, "email.order_confirmation", f"Bestellbestätigung {order.number}",
                   {"order_id": order.id, "to": cust.email}, requested_by=requested_by,
                   description="Bestellbestätigung mit Lieferzeit laut Lieferant (keine Datums-Zusage).")


def request_forward(session: Session, order: Order, requested_by: str = "user"):
    return request_action(
        session, "supplier.place_order", f"Bestellung {order.number} beim Lieferanten anlegen",
        {"order_id": order.id}, requested_by=requested_by,
        description=f"Verbindliche Lieferantenbestellung · Einkauf {order.supplier_cost + order.supplier_shipping_cost:.2f} €")


# ------------------------------------------------------------------ issue detection
def _open_issue(session: Session, kind: str, entity_type: str, entity_id: int) -> Issue | None:
    return session.exec(select(Issue).where(Issue.kind == kind, Issue.entity_type == entity_type,
                                            Issue.entity_id == entity_id, Issue.status == "open")).first()


def _raise(session, kind, entity_type, entity_id, title, desc, suggestion, severity="warning") -> int:
    if _open_issue(session, kind, entity_type, entity_id):
        return 0
    session.add(Issue(kind=kind, entity_type=entity_type, entity_id=entity_id, title=title, description=desc,
                      suggestion=suggestion, severity=severity))
    session.commit()
    notify(session, title, suggestion, level=severity, link="/orders", source="supplier-agent")
    return 1


def _resolve(session, kind, entity_type, entity_id) -> None:
    issue = _open_issue(session, kind, entity_type, entity_id)
    if issue:
        issue.status = "resolved"
        session.add(issue)
        session.commit()


def detect_issues(session: Session) -> dict:
    cfg = get_app_settings(session)
    th = cfg["thresholds"]
    now = utcnow()
    created = 0
    q = select(Order).where(Order.status.in_(["new", "forwarded", "shipped"]))
    if not cfg["simulation_mode"]:
        q = q.where(Order.is_simulated == False)  # noqa: E712
    for o in session.exec(q).all():
        late_forward = o.status == "new" and o.created_at < now - timedelta(hours=th["order_forward_hours"])
        if late_forward:
            created += _raise(session, "order_not_forwarded", "order", o.id,
                              f"{o.number} seit über {th['order_forward_hours']} h nicht weitergeleitet",
                              "Die Bestellung wurde noch nicht beim Lieferanten angelegt.",
                              "Weiterleitung an Lieferanten freigeben (Orders → Weiterleiten).")
        else:
            _resolve(session, "order_not_forwarded", "order", o.id)
        no_tracking = (o.status == "forwarded" and not o.tracking_number and o.forwarded_at
                       and o.forwarded_at < now - timedelta(days=th["tracking_missing_days"]))
        if no_tracking:
            created += _raise(session, "tracking_missing", "order", o.id, f"{o.number}: keine Sendungsnummer",
                              f"Seit {th['tracking_missing_days']} Tagen beim Lieferanten ohne Tracking.",
                              "Beim Lieferanten nachfragen und Kunden proaktiv über die Verzögerung informieren.")
        else:
            _resolve(session, "tracking_missing", "order", o.id)
        overdue = (o.status == "shipped" and o.shipped_at and o.delivery_days_max
                   and o.shipped_at + timedelta(days=o.delivery_days_max + 5) < now)
        if overdue:
            created += _raise(session, "delivery_overdue", "order", o.id, f"{o.number}: Lieferung überfällig",
                              f"Versendet am {o.shipped_at.date()}, Lieferzeit laut Lieferant {o.delivery_days_max} Tage.",
                              "Nachforschung beim Carrier, Kunden informieren; bei Verlust Ersatz oder Erstattung "
                              "(Freigabe nötig) anbieten.", severity="critical")
        else:
            _resolve(session, "delivery_overdue", "order", o.id)
        unpaid = o.channel == "own" and o.payment_status == "pending" and o.created_at < now - timedelta(hours=48)
        if unpaid:
            created += _raise(session, "payment_pending", "order", o.id, f"{o.number}: Zahlung offen",
                              "Seit 48 h keine Zahlungsbestätigung.",
                              "Nicht an den Lieferanten weiterleiten, solange die Zahlung fehlt.")
    for r in session.exec(select(ReturnRequest).where(ReturnRequest.status == "requested")).all():
        if r.created_at < now - timedelta(days=3):
            created += _raise(session, "return_open", "return", r.id, f"Retoure #{r.id} wartet seit 3 Tagen",
                              r.reason[:200], "Retoure prüfen und dem Kunden die nächsten Schritte senden.")
    return {"new_issues": created}


# ------------------------------------------------------------------ tracking
TRACK_STEPS = ["Label erstellt", "Im Sortierzentrum", "Exportverzollung", "Im Transit", "Importverzollung",
               "In Zustellung", "Zugestellt"]


def refresh_tracking(session: Session, order: Order, simulate: bool) -> dict:
    if not order.tracking_number:
        return {"order": order.number, "status": "kein Tracking"}
    if simulate or order.is_simulated:
        step = min(len(TRACK_STEPS) - 1, (order.tracking_info.get("step", 0) + 1))
        order.tracking_info = {"step": step, "events": TRACK_STEPS[: step + 1], "simulated": True}
        order.tracking_status = TRACK_STEPS[step]
        if step == len(TRACK_STEPS) - 1 and order.status != "delivered":
            order.status, order.delivered_at = "delivered", utcnow()
    else:
        from ..integrations.cj import CJClient

        data = CJClient(session).track(order.tracking_number)
        info = data[0] if data else {}
        order.tracking_info = info
        order.tracking_status = str(info.get("trackingStatus", ""))
        if info.get("lastMileCarrier"):
            order.carrier = info["lastMileCarrier"]
        if str(info.get("trackingStatus", "")).lower() in ("delivered", "zugestellt", "signed"):
            order.status, order.delivered_at = "delivered", utcnow()
    session.add(order)
    session.commit()
    return {"order": order.number, "status": order.tracking_status}
