"""Supplier Agent, Support Agent, Finance Agent."""
from __future__ import annotations

import random
import re

from sqlmodel import select

from ..integrations.cj import CJClient
from ..integrations.public_data import to_eur
from ..integrations.registry import is_configured
from ..models import (
    Action,
    Customer,
    Issue,
    Order,
    PriceHistory,
    Product,
    Supplier,
    SupplierOffer,
    Ticket,
    utcnow,
)
from ..services import finance
from ..services.content import support_reply
from ..services.orders import (
    detect_issues,
    order_facts,
    refresh_tracking,
    request_forward,
)
from .base import Agent, Param, Task, register


# ====================================================================== Supplier
def _landed(o: SupplierOffer) -> float:
    return (o.price or 0) + (o.shipping_cost or 0)


def compare_suppliers(ctx, product_id: int) -> dict:
    session = ctx.session
    p = session.get(Product, int(product_id))
    if not p:
        return {"summary": "Produkt nicht gefunden"}
    offers = session.exec(select(SupplierOffer).where(SupplierOffer.product_id == p.id)).all()
    if is_configured(session, "cj") and p.source == "cj" and len(offers) < 3:
        try:
            cj = CJClient(session)
            for alt in cj.search(p.keyword or p.title[:40], size=6):
                if alt["pid"] == p.source_id or any(o.external_id == alt["pid"] for o in offers):
                    continue
                o = SupplierOffer(product_id=p.id, platform="cj", external_id=alt["pid"], title=alt["title"],
                                  price=to_eur(alt["sell_price_usd"], "USD"), price_original=alt["sell_price_usd"],
                                  currency="USD", ship_from="CN", last_checked=utcnow(),
                                  url=f"https://cjdropshipping.com/product/-p-{alt['pid']}.html")
                session.add(o)
                offers.append(o)
            session.commit()
        except Exception as exc:
            ctx.log(f"CJ-Alternativen: {exc}")
    ranked = []
    for o in offers:
        complete = o.price is not None and o.shipping_cost is not None
        days = o.shipping_days_max or 30
        # lower is better: landed cost, plus 0.25 € per extra delivery day as a service-quality penalty
        rank_value = _landed(o) + 0.25 * days if complete else None
        sup = session.get(Supplier, o.supplier_id) if o.supplier_id else None
        ranked.append({"offer_id": o.id, "supplier": sup.name if sup else o.platform, "platform": o.platform,
                       "price": o.price, "shipping": o.shipping_cost, "landed": round(_landed(o), 2) if complete else None,
                       "days": f"{o.shipping_days_min or '?'}–{o.shipping_days_max or '?'}", "stock": o.stock,
                       "active": o.active, "rank_value": rank_value, "complete": complete,
                       "is_simulated": o.is_simulated})
    ranked.sort(key=lambda r: (r["rank_value"] is None, r["rank_value"] or 0))
    active = next((r for r in ranked if r["active"]), None)
    best = next((r for r in ranked if r["complete"]), None)
    recommendation = "Aktueller Lieferant ist die beste vollständige Option."
    if best and active and best["offer_id"] != active["offer_id"] and active["rank_value"] and \
            best["rank_value"] < active["rank_value"] * 0.92:
        recommendation = (f"Wechsel zu {best['supplier']} spart {active['landed'] - best['landed']:.2f} € je Stück "
                          f"(Lieferzeit {best['days']} Tage). Wechsel benötigt Freigabe.")
        ctx.request_action("supplier.switch", f"Lieferantenwechsel für „{p.title[:40]}“",
                           {"offer_id": best["offer_id"], "product_id": p.id}, description=recommendation)
    elif best and not active:
        recommendation = f"Kein aktiver Lieferant. Empfehlung: {best['supplier']} ({best['landed']} € inkl. Versand)."
    return {"summary": recommendation, "ranking": ranked}


def monitor_prices(ctx) -> dict:
    session, cfg = ctx.session, ctx.cfg
    th = cfg["thresholds"]
    offers = session.exec(select(SupplierOffer).where(SupplierOffer.active == True)).all()  # noqa: E712
    changes, alerts = 0, 0
    cj = None
    for o in offers:
        old_price = o.price
        try:
            if o.is_simulated:
                if not ctx.simulate:
                    continue
                o.price = round((o.price or 0) * random.uniform(0.97, 1.06), 2)
                o.stock = max(0, (o.stock or 300) - random.randint(0, 40))
            elif o.platform == "cj" and o.variant_id and is_configured(session, "cj"):
                cj = cj or CJClient(session)
                v = (cj.product(o.external_id).get("variants") or [])
                var = next((x for x in v if x.get("vid") == o.variant_id), v[0] if v else {})
                if var.get("variantSellPrice"):
                    o.price_original = float(var["variantSellPrice"])
                    o.price = to_eur(o.price_original, "USD")
                stock = cj.stock_by_vid(o.variant_id)
                if stock:
                    o.stock = sum(int(s.get("totalInventoryNum") or s.get("storageNum") or 0) for s in stock)
            else:
                continue
        except Exception as exc:
            ctx.log(f"Angebot {o.id}: {exc}")
            continue
        o.last_checked = utcnow()
        session.add(o)
        session.add(PriceHistory(offer_id=o.id, price=o.price, shipping_cost=o.shipping_cost, stock=o.stock,
                                 is_simulated=o.is_simulated))
        p = session.get(Product, o.product_id)
        if old_price and o.price and abs(o.price - old_price) / old_price * 100 >= th["price_change_alert_pct"]:
            changes += 1
            ctx.notify(f"Preisänderung: {p.title[:40]}", f"{old_price:.2f} € → {o.price:.2f} €", "warning", "/suppliers")
        if p:
            p.purchase_price = o.price
            session.add(p)
            if o.stock is not None and o.stock < th["low_stock"]:
                alerts += _issue(session, "stock_low", "product", p.id, f"Niedriger Bestand: {p.title[:40]}",
                                 f"Nur noch {o.stock} Stück beim Lieferanten.",
                                 "Alternativen Lieferanten prüfen (Suppliers → Vergleichen) oder Produkt pausieren.")
            if p.status in ("approved", "listed") and p.purchase_price and p.shipping_cost is not None:
                price = p.target_price or finance.suggested_price(p.purchase_price, p.shipping_cost, cfg)
                ue = finance.unit_economics(price, p.purchase_price, p.shipping_cost, cfg)
                if ue["margin_pct"] < th["min_margin_pct"]:
                    alerts += _issue(session, "low_margin", "product", p.id, f"Marge zu niedrig: {p.title[:40]}",
                                     f"Netto-Marge {ue['margin_pct']} % < Ziel {th['min_margin_pct']} %.",
                                     "Preis anpassen (Freigabe), Lieferant wechseln oder Produkt pausieren.")
    session.commit()
    return {"summary": f"{len(offers)} aktive Angebote geprüft, {changes} Preisänderungen, {alerts} neue Warnungen"}


def _issue(session, kind, et, eid, title, desc, sugg) -> int:
    if session.exec(select(Issue).where(Issue.kind == kind, Issue.entity_id == eid, Issue.status == "open")).first():
        return 0
    session.add(Issue(kind=kind, entity_type=et, entity_id=eid, title=title, description=desc, suggestion=sugg))
    session.commit()
    return 1


def check_orders(ctx) -> dict:
    session = ctx.session
    tracked = 0
    for o in session.exec(select(Order).where(Order.status.in_(["forwarded", "shipped"]))).all():
        if o.is_simulated and not ctx.simulate:
            continue
        if o.is_simulated and o.status == "forwarded" and o.tracking_number:
            o.status, o.shipped_at = "shipped", utcnow()
            session.add(o)
            session.commit()
        try:
            if o.tracking_number and (o.is_simulated or is_configured(session, "cj")):
                refresh_tracking(session, o, ctx.simulate)
                tracked += 1
        except Exception as exc:
            ctx.log(f"Tracking {o.number}: {exc}")
    res = detect_issues(session)
    return {"summary": f"{tracked} Sendungen aktualisiert, {res['new_issues']} neue Probleme erkannt"}


def forward_paid_orders(ctx) -> dict:
    session = ctx.session
    open_actions = session.exec(select(Action).where(Action.type == "supplier.place_order",
                                                     Action.status.in_(["pending", "approved"]))).all()
    already = {a.payload.get("order_id") for a in open_actions}
    n = 0
    for o in session.exec(select(Order).where(Order.status == "new")).all():
        if o.id in already:
            continue
        if o.payment_status in ("paid", "simulated") and (ctx.simulate or not o.is_simulated):
            request_forward(session, o, requested_by="agent:supplier")
            n += 1
    return {"summary": f"{n} bezahlte Bestellungen zur Weiterleitung vorgelegt (Freigabe erforderlich)"}


@register
class SupplierAgent(Agent):
    key = "supplier"
    name = "Supplier Agent"
    role = "Vergleicht Lieferanten, überwacht Preise/Lager, verfolgt Sendungen und erkennt Bestellprobleme."
    data_access = ["Lieferanten & Angebote", "Preis-/Lagerhistorie", "Bestellungen", "CJ API", "Schwellenwerte"]
    icon = "truck"

    def define_tasks(self):
        return [
            Task("compare", "Lieferanten vergleichen", "Angebote nach Einstandspreis und Lieferzeit ranken.",
                 compare_suppliers, [Param("product_id", "Produkt", "product", required=True)], schedulable=False),
            Task("monitor", "Preise & Lager prüfen", "Aktive Angebote aktualisieren, Änderungen melden.", monitor_prices),
            Task("check_orders", "Bestellungen prüfen", "Tracking aktualisieren und Probleme erkennen.", check_orders),
            Task("forward_paid", "Bezahlte weiterleiten", "Bezahlte Bestellungen zur Lieferantenbestellung vorlegen.",
                 forward_paid_orders),
        ]


# ====================================================================== Support
STOPWORDS = {
    "de": {"und", "ich", "nicht", "ist", "meine", "bestellung", "wo", "das", "die", "der", "mit", "hallo", "bitte"},
    "en": {"the", "and", "my", "is", "order", "where", "not", "with", "hello", "please", "does", "this", "how"},
    "fr": {"le", "la", "et", "ma", "commande", "où", "est", "pas", "bonjour", "avec", "merci"},
    "es": {"el", "la", "y", "mi", "pedido", "dónde", "está", "no", "hola", "con", "gracias"},
    "it": {"il", "la", "e", "mio", "ordine", "dove", "non", "ciao", "con", "grazie"},
    "nl": {"de", "het", "en", "mijn", "bestelling", "waar", "niet", "hallo", "met", "bedankt"},
}
INTENTS = [
    ("legal", ["anwalt", "lawyer", "verbraucherzentrale", "polizei", "police", "chargeback", "klage", "abmahnung",
               "avocat", "abogado"]),
    ("refund", ["geld zurück", "erstatt", "refund", "money back", "rembourse", "reembols", "rimborso"]),
    ("return", ["rücksend", "zurückschick", "widerruf", "return", "retour", "devolu", "reso"]),
    ("cancel", ["storn", "cancel", "annul", "cancelar"]),
    ("complaint", ["kaputt", "defekt", "beschädigt", "broken", "damaged", "falsch", "wrong item", "enttäuscht",
                   "beschwerde", "complaint", "cassé", "roto"]),
    ("order_status", ["wo ist", "where is", "status", "noch nicht angekommen", "not arrived", "warte", "waiting",
                      "tracking", "sendung", "paket", "colis", "paquete"]),
    ("shipping", ["versand", "lieferzeit", "shipping", "deliver", "ship to", "livraison", "envío", "spedizione"]),
    # any remaining question ends up here ("?" catches every language)
    ("product_question", ["frage", "question", "pregunta", "domanda", "vraag", "größe", "size", "taille", "talla",
                          "material", "kompatibel", "compatible", "funktioniert", "fonctionne", "funciona", "sirve",
                          "?"]),
]
ANGRY = ["unverschämt", "frechheit", "betrug", "scam", "fraud", "wütend", "angry", "nie wieder", "never again",
         "sofort", "immediately", "!!!", "skandal", "lächerlich", "ridiculous"]
ESCALATE = {"legal", "refund", "complaint", "cancel"}


def detect_language(text: str) -> str:
    words = set(re.findall(r"[a-zàâçéèêëîïôûùüÿñæœäöß]+", text.lower()))
    scores = {lang: len(words & sw) for lang, sw in STOPWORDS.items()}
    lang = max(scores, key=scores.get)
    return lang if scores[lang] > 0 else "en"


def classify(text: str) -> tuple[str, str]:
    t = text.lower()
    intent = next((name for name, kws in INTENTS if any(k in t for k in kws)), "other")
    sentiment = "negative" if any(a in t for a in ANGRY) or intent in ("complaint", "legal") else "neutral"
    return intent, sentiment


def triage(ctx) -> dict:
    session = ctx.session
    tickets = session.exec(select(Ticket).where(Ticket.status == "open")).all()
    drafted = escalated = auto_requested = 0
    for t in tickets:
        if t.is_simulated and not ctx.simulate:
            continue
        t.language = detect_language(t.message)
        t.intent, t.sentiment = classify(t.message)
        order = None
        m = re.search(r"\bDA-\d{6}-\d{4}\b", t.message.upper())
        if m:
            order = session.exec(select(Order).where(Order.number == m.group(0))).first()
            # Only use an order quoted by number if it belongs to the person writing; otherwise share no order facts.
            owner = session.get(Customer, order.customer_id) if order and order.customer_id else None
            if order and not (owner and t.customer_email and owner.email == t.customer_email.lower()):
                order = None
        if not order and t.customer_email:
            cust = session.exec(select(Customer).where(Customer.email == t.customer_email.lower())).first()
            if cust:
                order = session.exec(select(Order).where(Order.customer_id == cust.id)
                                     .order_by(Order.created_at.desc())).first()
        facts = {"order": order_facts(session, order) if order else None,
                 "shop_policy": "14 Tage Widerrufsrecht; Lieferzeiten nur laut Lieferant, keine Datumszusage."}
        if order:
            t.order_number = order.number
        reply, provider = support_reply(session, t, facts, t.language)
        ctx.used(provider)
        t.draft_reply, t.facts_used, t.generated_by = reply, facts, provider
        reasons = []
        if t.intent in ESCALATE:
            reasons.append(f"Anliegen „{t.intent}“ braucht menschliche Entscheidung")
        if t.sentiment == "negative":
            reasons.append("Verärgerte:r Kund:in")
        if t.intent in ("order_status", "shipping") and not order:
            reasons.append("Bestellung nicht gefunden")
        if t.intent in ("product_question", "other"):
            reasons.append("Frage ohne belegte Fakten – Antwortentwurf vor dem Senden prüfen")
        if reasons:
            t.status, t.escalation_reason = "escalated", "; ".join(reasons)
            escalated += 1
            ctx.notify(f"Support: Ticket #{t.id} eskaliert", t.escalation_reason, "warning", "/customers")
        else:
            t.status = "draft_ready"
            drafted += 1
            if ctx.cfg["mode"] == "autopilot" and "email.send_customer" in ctx.cfg["autopilot_allowlist"] \
                    and t.intent in ("order_status", "shipping") and order:
                session.add(t)
                session.commit()
                ctx.request_action("email.send_customer", f"Antwort an {t.customer_email}", {"ticket_id": t.id})
                auto_requested += 1
        session.add(t)
        session.commit()
    return {"summary": f"{len(tickets)} Tickets: {drafted} Antwortentwürfe, {escalated} an Menschen eskaliert"
                       + (f", {auto_requested} automatisch beantwortet" if auto_requested else "")}


def fetch_inbox(ctx) -> dict:
    from ..integrations.mailer import fetch_unseen

    if not is_configured(ctx.session, "imap"):
        return {"summary": "IMAP nicht konfiguriert – Tickets kommen über Kontaktformular oder manuell"}
    mails = fetch_unseen(ctx.session)
    for m in mails:
        ctx.session.add(Ticket(customer_email=m["from_email"], customer_name=m["from_name"], subject=m["subject"],
                               message=m["body"], channel="email"))
    ctx.session.commit()
    return {"summary": f"{len(mails)} neue E-Mails als Tickets importiert"}


@register
class SupportAgent(Agent):
    key = "support"
    name = "Support Agent"
    role = "Beantwortet Kundenanfragen mehrsprachig auf Basis echter Bestelldaten und eskaliert Komplexes."
    data_access = ["Tickets", "Bestellungen & Tracking (lesen)", "Kund:innen (Name, E-Mail)", "Shop-Richtlinien"]
    icon = "headphones"

    def define_tasks(self):
        return [
            Task("fetch_inbox", "Postfach abrufen", "Neue E-Mails per IMAP als Tickets importieren.", fetch_inbox),
            Task("triage", "Tickets bearbeiten", "Sprache, Anliegen, Stimmung erkennen; Antwort entwerfen; eskalieren.",
                 triage),
        ]


# ====================================================================== Finance
def finance_report(ctx, days: int = 30) -> dict:
    session, cfg = ctx.session, ctx.cfg
    pnl = finance.profit_and_loss(session, days=int(days))
    budget = finance.budget_status(session)
    products = finance.product_profitability(session, days=90)
    bad = [p for p in products if p["unprofitable"]]
    if budget["level"] != "ok":
        ctx.notify("Budget-Warnung", f"Ausgegeben {budget['spent']:.2f} € von {budget['budget']:.2f} €, "
                                     f"Prognose {budget['projected']:.2f} €", budget["level"], "/finances")
    for p in bad[:5]:
        ctx.notify(f"Unrentabel: {p['title'][:40]}", f"Marge {p['margin_pct']} % (Ziel {cfg['thresholds']['min_margin_pct']} %)",
                   "warning", "/finances")
    return {"summary": f"Gewinn {days} Tage: {pnl['profit']:.2f} € bei {pnl['orders']} Bestellungen; "
                       f"Budget {budget['level']}; {len(bad)} unrentable Produkte",
            "pnl": pnl, "budget": budget, "unprofitable": bad}


def margin_check(ctx) -> dict:
    session, cfg = ctx.session, ctx.cfg
    out = []
    for p in session.exec(select(Product).where(Product.status.in_(["candidate", "approved", "listed"]))).all():
        if p.purchase_price is None or p.shipping_cost is None:
            continue
        price = p.target_price or finance.suggested_price(p.purchase_price, p.shipping_cost, cfg)
        ue = finance.unit_economics(price, p.purchase_price, p.shipping_cost, cfg)
        out.append({"product_id": p.id, "title": p.title, "price": price, **ue})
    low = [x for x in out if x["margin_pct"] < cfg["thresholds"]["min_margin_pct"]]
    return {"summary": f"{len(out)} Produkte kalkuliert, {len(low)} unter Zielmarge", "products": out}


@register
class FinanceAgent(Agent):
    key = "finance"
    name = "Finance Agent"
    role = "Berechnet den tatsächlichen Gewinn, überwacht Budget und Produkt-Rentabilität."
    data_access = ["Bestellungen (Beträge)", "Ausgaben", "Gebühren-/Steuer-Einstellungen", "Produktkosten"]
    icon = "wallet"

    def define_tasks(self):
        return [
            Task("report", "Finanzbericht", "GuV, Budget und unrentable Produkte prüfen.", finance_report,
                 [Param("days", "Zeitraum (Tage)", "number", 30)]),
            Task("margin_check", "Margen kalkulieren", "Stückkosten-Rechnung für alle aktiven Produkte.", margin_check),
        ]
