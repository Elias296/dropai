"""Simulation mode test data. Every row created here has is_simulated=True and
is shown with a SIM badge. It exists to test the workflows end to end; it is
never mixed into real figures once simulation mode is switched off.
"""
from __future__ import annotations

import random
from datetime import timedelta

from sqlmodel import Session, select

from ..models import (
    ContentPost,
    Customer,
    Expense,
    Issue,
    Order,
    OrderItem,
    PriceHistory,
    Product,
    ReturnRequest,
    Review,
    Store,
    StoreProduct,
    Supplier,
    SupplierOffer,
    Ticket,
    VisitEvent,
    utcnow,
)

# Generic, brand-free items with plausible supplier price ranges (EUR) – TEST DATA.
CATALOG = [
    ("Faltbare Silikon-Brotdose 3er-Set", "Küche", "lunch box", 3.9, 2.1, (7, 12)),
    ("LED-Nachtlicht mit Bewegungssensor (2 Stück)", "Wohnen", "nachtlicht", 4.6, 1.9, (8, 14)),
    ("Selbstreinigende Fellbürste für Hunde und Katzen", "Haustier", "fellbürste", 3.2, 1.8, (7, 12)),
    ("Kabel-Organizer-Box für Steckdosenleisten", "Büro", "kabelbox", 5.8, 2.9, (9, 15)),
    ("Widerstandsbänder-Set mit 5 Stärken", "Fitness", "widerstandsband", 4.1, 2.2, (8, 13)),
    ("Laptopständer aus Aluminium, faltbar", "Büro", "laptopständer", 8.9, 3.4, (8, 14)),
    ("Kühlmatte für Hunde, selbstkühlend", "Haustier", "kühlmatte hund", 6.2, 3.1, (9, 15)),
    ("Fusselrolle wiederverwendbar (Haustierhaare)", "Haushalt", "fusselrolle", 2.7, 1.6, (7, 12)),
    ("Pflanzen-Bewässerungskugeln aus Glas (4 Stück)", "Garten", "bewässerungskugel", 4.9, 2.7, (10, 18)),
    ("Rutschfeste Yogamatte 6 mm", "Fitness", "yogamatte", 7.5, 4.2, (9, 16)),
    ("Magnetische Messerleiste Edelstahl", "Küche", "magnetleiste", 6.4, 2.8, (9, 15)),
    ("Schreibtisch-Organizer aus Bambus", "Büro", "schreibtisch organizer", 7.1, 3.3, (10, 16)),
]


def sim_products_for(keyword: str, limit: int = 6) -> list[tuple]:
    kw = keyword.lower().strip()
    hits = [c for c in CATALOG if kw and (kw in c[0].lower() or kw in c[2] or kw in c[1].lower())]
    if len(hits) < limit:  # top up with a stable pseudo-random pick so a demo search is never empty
        rest = [c for c in CATALOG if c not in hits]
        hits += random.Random(kw).sample(rest, k=min(limit - len(hits), len(rest)))
    return hits[:limit]


def add_sim_product(session: Session, item: tuple) -> Product:
    title, category, keyword, price, ship, (dmin, dmax) = item
    sup = session.exec(select(Supplier).where(Supplier.name == "Sim-Lieferant A")).first()
    if not sup:
        sup = Supplier(name="Sim-Lieferant A", platform="simulation", country="CN", rating=4.4, is_simulated=True)
        session.add(sup)
        session.commit()
        session.refresh(sup)
    p = Product(title=title, category=category, keyword=keyword, source="simulation", purchase_price=price,
                shipping_cost=ship, shipping_days_min=dmin, shipping_days_max=dmax, is_simulated=True,
                description=f"Simulationsartikel für Tests: {title}.", supplier_rating=4.4)
    session.add(p)
    session.commit()
    session.refresh(p)
    session.add(SupplierOffer(product_id=p.id, supplier_id=sup.id, platform="simulation", title=title, price=price,
                              shipping_cost=ship, shipping_days_min=dmin, shipping_days_max=dmax, stock=500,
                              ship_from="CN", active=True, is_simulated=True, last_checked=utcnow()))
    # an alternative, slower but cheaper offer so the supplier comparison has something to compare
    sup_b = session.exec(select(Supplier).where(Supplier.name == "Sim-Lieferant B")).first()
    if not sup_b:
        sup_b = Supplier(name="Sim-Lieferant B", platform="simulation", country="CN", rating=4.1, is_simulated=True)
        session.add(sup_b)
        session.commit()
        session.refresh(sup_b)
    session.add(SupplierOffer(product_id=p.id, supplier_id=sup_b.id, platform="simulation", title=title,
                              price=round(price * 0.88, 2), shipping_cost=round(ship * 1.1, 2),
                              shipping_days_min=dmin + 4, shipping_days_max=dmax + 6, stock=120, ship_from="CN",
                              is_simulated=True, last_checked=utcnow()))
    session.commit()
    return p


def seed_history(session: Session, store: Store, days: int = 30) -> dict:
    """Simulated orders, visits, tickets, expenses for a store (for dashboard testing)."""
    from .orders import create_order

    rnd = random.Random(42)
    sps = session.exec(select(StoreProduct).where(StoreProduct.store_id == store.id)).all()
    if not sps:
        return {"orders": 0}
    now = utcnow()
    countries = ["DE"] * 6 + ["AT", "CH"]
    names = ["Test Kundin", "Test Kunde", "Max Muster", "Erika Muster", "Sim User"]
    n_orders = 0
    for d in range(days, 0, -1):
        day = now - timedelta(days=d)
        visits = rnd.randint(15, 60)
        for _ in range(visits):
            src = rnd.choice(["tiktok", "pinterest", "instagram", "", "", "youtube"])
            session.add(VisitEvent(store_id=store.id, event="pageview", path="/", entry=True, utm_source=src,
                                   is_simulated=True, created_at=day + timedelta(minutes=rnd.randint(0, 1400))))
        for _ in range(rnd.choices([0, 1, 2, 3], weights=[4, 4, 2, 1])[0]):
            sp = rnd.choice(sps)
            i = n_orders
            o = create_order(session, store, [(sp, rnd.choice([1, 1, 1, 2]))],
                             {"email": f"sim{i}@example.com", "name": rnd.choice(names),
                              "country": rnd.choice(countries),
                              "address": {"line1": "Musterstraße 1", "city": "Musterstadt", "zip": "12345"}},
                             payment_status="simulated", is_simulated=True,
                             utm={"utm_source": rnd.choice(["tiktok", "pinterest", "instagram"])}, notify_user=False)
            o.created_at = day + timedelta(hours=rnd.randint(8, 22))
            age = d
            if age > 12:
                o.status, o.forwarded_at, o.shipped_at, o.delivered_at = "delivered", o.created_at, o.created_at, o.created_at
                o.tracking_number, o.tracking_status, o.confirmation_sent = f"SIMTRACK{o.id:06d}", "Zugestellt", True
            elif age > 3:
                o.status, o.forwarded_at, o.shipped_at = "shipped", o.created_at, o.created_at + timedelta(days=2)
                o.tracking_number, o.tracking_status, o.confirmation_sent = f"SIMTRACK{o.id:06d}", "Im Transit", True
            elif age > 1:
                o.status, o.forwarded_at, o.confirmation_sent = "forwarded", o.created_at, True
            session.add(o)
            if age > 12 and rnd.random() < 0.08:
                o.refunded_amount = o.total
                o.status, o.payment_status = "refunded", "refunded"
                session.add(ReturnRequest(order_id=o.id, reason="Simuliert: Artikel gefiel nicht", status="refunded",
                                          refund_amount=o.total, return_shipping_cost=4.5, is_simulated=True,
                                          created_at=o.created_at + timedelta(days=15)))
            elif age > 12 and rnd.random() < 0.35:
                items = session.exec(select(OrderItem).where(OrderItem.order_id == o.id)).all()
                session.add(Review(store_product_id=items[0].store_product_id, order_id=o.id,
                                   rating=rnd.choice([3, 4, 4, 5, 5]), text="(Simulierte Testbewertung)",
                                   author="Sim", approved=True, is_simulated=True))
            n_orders += 1
        if d % 7 == 0:
            session.add(Expense(date=day, category="samples", amount=round(rnd.uniform(8, 20), 2),
                                description="Simuliert: Musterbestellung", is_simulated=True))
    session.commit()
    msgs = [
        ("Wo ist meine Bestellung? Ich warte schon seit 10 Tagen.", "Lieferstatus"),
        ("Hallo, das Produkt ist kaputt angekommen. Ich möchte mein Geld zurück!", "Defekt"),
        ("Hi, does this ship to Austria and how long does it take?", "Shipping question"),
    ]
    orders = session.exec(select(Order).where(Order.store_id == store.id, Order.status == "shipped")).all()
    for i, (msg, subj) in enumerate(msgs):
        ref = orders[i % len(orders)] if orders and i == 0 else None
        cust = session.get(Customer, ref.customer_id) if ref else None
        session.add(Ticket(customer_email=cust.email if cust else f"sim-ticket{i}@example.com",
                           customer_name=cust.name if cust else "Sim Kunde", subject=subj,
                           message=msg + (f" Bestellnummer {ref.number}" if ref else ""), channel="email",
                           is_simulated=True))
    session.commit()
    return {"orders": n_orders}


def clear_simulated(session: Session) -> dict:
    counts = {}
    sim_orders = [o.id for o in session.exec(select(Order).where(Order.is_simulated == True)).all()]  # noqa: E712
    for model in (Review, ReturnRequest):
        rows = session.exec(select(model).where(model.is_simulated == True)).all()  # noqa: E712
        counts[model.__name__] = len(rows)
        for r in rows:
            session.delete(r)
    for it in session.exec(select(OrderItem).where(OrderItem.order_id.in_(sim_orders))).all():
        session.delete(it)
    for model in (Order, Ticket, VisitEvent, Expense, Customer):
        rows = session.exec(select(model).where(model.is_simulated == True)).all()  # noqa: E712
        counts[model.__name__] = len(rows)
        for r in rows:
            session.delete(r)
    session.commit()
    sim_products = [p.id for p in session.exec(select(Product).where(Product.is_simulated == True)).all()]  # noqa: E712
    for sp in session.exec(select(StoreProduct).where(StoreProduct.product_id.in_(sim_products))).all():
        session.delete(sp)
    for cp in session.exec(select(ContentPost).where(ContentPost.product_id.in_(sim_products))).all():
        session.delete(cp)
    offers = session.exec(select(SupplierOffer).where(SupplierOffer.product_id.in_(sim_products))).all()
    for ph in session.exec(select(PriceHistory).where(PriceHistory.offer_id.in_([o.id for o in offers]))).all():
        session.delete(ph)
    for o in offers:
        session.delete(o)
    session.commit()
    for p in session.exec(select(Product).where(Product.is_simulated == True)).all():  # noqa: E712
        session.delete(p)
    for s in session.exec(select(Supplier).where(Supplier.is_simulated == True)).all():  # noqa: E712
        session.delete(s)
    for i in session.exec(select(Issue)).all():
        if i.entity_type == "order" and i.entity_id in sim_orders:
            session.delete(i)
    session.commit()
    counts["Product"] = len(sim_products)
    # Demo stores go too, unless real orders were placed in them meanwhile.
    removed_stores = 0
    for store in session.exec(select(Store).where(Store.is_simulated == True)).all():  # noqa: E712
        if session.exec(select(Order).where(Order.store_id == store.id)).first():
            continue
        for model in (StoreProduct, ContentPost, VisitEvent):
            for row in session.exec(select(model).where(model.store_id == store.id)).all():
                session.delete(row)
        session.delete(store)
        removed_stores += 1
    session.commit()
    counts["Store"] = removed_stores
    return counts
