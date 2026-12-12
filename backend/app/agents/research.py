"""Research Agent and Trend Agent."""
from __future__ import annotations

import re

from sqlmodel import select

from ..integrations import marketplaces
from ..integrations.cj import CJClient
from ..integrations.public_data import google_daily_trends, to_eur, wikipedia_interest
from ..integrations.registry import is_configured
from ..llm import generate_json
from ..models import Product, Supplier, SupplierOffer, Trend, utcnow
from ..services.compliance import check_product
from ..services.scoring import PROFILES, score_product
from ..services.simulation import add_sim_product, sim_products_for
from .base import Agent, Param, Task, register

STOP = {"und", "mit", "für", "the", "and", "for", "set", "stück", "pcs", "with", "von", "aus", "der", "die", "das"}


def tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-zäöüß0-9]{4,}", (text or "").lower()) if t not in STOP}


def enrich(ctx, p: Product) -> Product:
    """Collect measured signals from every connected source, then check + score."""
    session, cfg = ctx.session, ctx.cfg
    signals = dict(p.signals or {})
    kw = p.keyword or p.title
    try:
        wiki = wikipedia_interest(kw, "de") or wikipedia_interest(kw, "en")
        signals["wikipedia"] = wiki
        ctx.log(f"Wikipedia: {wiki['article'] if wiki else 'kein passender Artikel'}")
    except Exception as exc:
        ctx.log(f"Wikipedia nicht verfügbar: {exc}")
    if is_configured(session, "ebay"):
        try:
            eb = marketplaces.ebay_search(session, kw, "EBAY_DE")
            signals["ebay"] = eb
            if eb.get("median_price"):
                p.market_price = eb["median_price"]
                p.market_price_source = f"eBay-Median aktiver Angebote (n={eb['sample_size']})"
        except Exception as exc:
            ctx.log(f"eBay-Fehler: {exc}")
    if is_configured(session, "youtube"):
        try:
            signals["youtube"] = marketplaces.youtube_stats(session, kw, region=cfg["markets"][0])
        except Exception as exc:
            ctx.log(f"YouTube-Fehler: {exc}")
    recent = session.exec(select(Trend).order_by(Trend.fetched_at.desc()).limit(300)).all()
    kw_tokens = tokens(kw)
    match = next((t for t in recent if kw_tokens & tokens(t.keyword)), None)
    signals["google_trends_match"] = {"keyword": match.keyword, "geo": match.geo, "traffic": match.traffic} \
        if match else None
    signals["updated_at"] = utcnow().isoformat()
    p.signals = signals
    comp = check_product(p.title, p.description, p.category, ships_from_outside_eu=True)
    if (p.compliance or {}).get("override_reason"):
        comp["override_reason"] = p.compliance["override_reason"]
    p.compliance = comp
    result = score_product(p, cfg)
    p.score, p.score_coverage = result["score"], result["coverage"]
    p.score_breakdown, p.score_summary = result["breakdown"], result["summary"]
    if comp["status"] == "blocked" and not comp.get("override_reason"):
        p.status = "blocked"
    elif p.status == "blocked":
        p.status = "candidate"
    p.updated_at = utcnow()
    session.add(p)
    session.commit()
    session.refresh(p)
    return p


def _english_query(ctx, keyword: str) -> str | None:
    """CJ's catalogue is English only; translate a search term with the local model."""
    data, provider = generate_json(
        ctx.session, "You translate e-commerce search terms into short English product search queries.",
        f'Search term: "{keyword}"\nReturn {{"query": "<English product search query, 1-4 words>"}}.', max_tokens=60)
    query = str((data or {}).get("query") or "").strip()
    if not query or query.lower() == keyword.lower():
        return None
    ctx.used(provider)
    return query


def _cj_import(ctx, keyword: str, limit: int) -> list[Product]:
    session, cfg = ctx.session, ctx.cfg
    cj = CJClient(session)
    sup = session.exec(select(Supplier).where(Supplier.platform == "cj")).first()
    if not sup:
        sup = Supplier(name="CJdropshipping", platform="cj", country="CN")
        session.add(sup)
        session.commit()
        session.refresh(sup)
    created = []
    dest = cfg["markets"][0]
    items = cj.search(keyword, size=limit)
    if not items:
        english = _english_query(ctx, keyword)
        if english:
            ctx.log(f'Keine Treffer für "{keyword}", suche auf Englisch: "{english}"')
            items = cj.search(english, size=limit)
    for item in items[:limit]:
        if session.exec(select(Product).where(Product.source == "cj", Product.source_id == item["pid"])).first():
            continue
        detail = cj.product(item["pid"])
        variants = detail.get("variants") or []
        v = variants[0] if variants else {}
        vid = v.get("vid", "")
        price_usd = float(v.get("variantSellPrice") or item["sell_price_usd"] or 0) or None
        ship_usd, dmin, dmax, method = None, None, None, ""
        if vid:
            options = [o for o in cj.freight(vid, dest=dest) if o["price_usd"] is not None]
            if options:
                best = min(options, key=lambda o: (o["price_usd"], o["days_max"] or 99))
                ship_usd, dmin, dmax, method = best["price_usd"], best["days_min"], best["days_max"], best["method"]
        images = [detail.get("bigImage") or item["image"]] + (detail.get("productImageSet") or [])[:4]
        p = Product(title=item["title"], keyword=keyword, category=item["category"], source="cj",
                    source_id=item["pid"], source_url=f"https://cjdropshipping.com/product/-p-{item['pid']}.html",
                    image_url=images[0] or "", images=[i for i in images if i],
                    description=re.sub(r"<[^>]+>", " ", detail.get("description", ""))[:3000],
                    purchase_price_original=price_usd, purchase_currency="USD",
                    purchase_price=to_eur(price_usd, "USD"), shipping_cost=to_eur(ship_usd, "USD"),
                    shipping_days_min=dmin, shipping_days_max=dmax)
        session.add(p)
        session.commit()
        session.refresh(p)
        session.add(SupplierOffer(product_id=p.id, supplier_id=sup.id, platform="cj", external_id=item["pid"],
                                  variant_id=vid, title=item["title"], price=p.purchase_price,
                                  price_original=price_usd, currency="USD", shipping_cost=p.shipping_cost,
                                  shipping_method=method, shipping_days_min=dmin, shipping_days_max=dmax,
                                  stock=item.get("inventory"), ship_from="CN", url=p.source_url, active=True,
                                  last_checked=utcnow()))
        session.commit()
        created.append(p)
        ctx.log(f"CJ: {p.title[:60]} – {p.purchase_price} € + {p.shipping_cost} € Versand")
    return created


def _ali_import(ctx, keyword: str, limit: int) -> list[Product]:
    session = ctx.session
    created = []
    for it in marketplaces.aliexpress_search(session, keyword, ctx.cfg["markets"][0], page_size=limit):
        if session.exec(select(Product).where(Product.source == "aliexpress", Product.source_id == it["id"])).first():
            continue
        p = Product(title=it["title"], keyword=keyword, category=it["category"], source="aliexpress",
                    source_id=it["id"], source_url=it["url"], image_url=it["image"], images=[it["image"]],
                    purchase_price=it["price_eur"], signals={"aliexpress": {"volume_30d": it["volume_30d"],
                                                                            "rating_pct": it["rating_pct"]}})
        session.add(p)
        session.commit()
        session.refresh(p)
        created.append(p)
    return created


def search_products(ctx, keyword: str, limit: int = 5) -> dict:
    session = ctx.session
    limit = int(limit or 5)
    created: list[Product] = []
    sources = []
    if is_configured(session, "cj"):
        created += _cj_import(ctx, keyword, limit)
        sources.append("CJdropshipping")
    if is_configured(session, "aliexpress"):
        try:
            created += _ali_import(ctx, keyword, limit)
            sources.append("AliExpress")
        except Exception as exc:
            ctx.log(f"AliExpress-Fehler: {exc}")
    if not sources:
        if not ctx.simulate:
            return {"summary": "Keine Lieferanten-API verbunden. CJdropshipping-Key in Settings eintragen oder "
                               "Produkt manuell anlegen.", "created": []}
        for item in sim_products_for(keyword, limit):
            if not session.exec(select(Product).where(Product.title == item[0])).first():
                created.append(add_sim_product(session, item))
        sources.append("Simulationskatalog")
        ctx.log("Kein Lieferanten-Key: Simulationskatalog verwendet (Preise sind Testdaten)")
    for p in created:
        enrich(ctx, p)
    blocked = sum(1 for p in created if p.status == "blocked")
    return {"summary": f"{len(created)} Produkte aus {', '.join(sources)} importiert und bewertet"
                       + (f", {blocked} wegen Compliance gesperrt" if blocked else ""),
            "created": [p.id for p in created]}


def rescore(ctx, product_id: int | None = None) -> dict:
    q = select(Product)
    if product_id:
        q = q.where(Product.id == int(product_id))
    products = ctx.session.exec(q).all()
    for p in products:
        enrich(ctx, p)
    return {"summary": f"{len(products)} Produkte neu bewertet"}


@register
class ResearchAgent(Agent):
    key = "research"
    name = "Research Agent"
    role = "Findet Produkte bei Lieferanten, sammelt Marktdaten und bewertet sie (Score 0–100 mit Begründung)."
    data_access = ["Produkte", "Lieferanten-APIs (CJ, AliExpress)", "Marktdaten (Wikipedia, eBay, YouTube)",
                   "Trend-Daten", "Einstellungen (Gebühren, Märkte)"]
    icon = "search"

    def define_tasks(self):
        return [
            Task("search", "Produkte suchen", "Sucht Produkte zu einem Keyword und bewertet sie.", search_products,
                 [Param("keyword", "Keyword", required=True), Param("limit", "Anzahl", "number", 5)],
                 schedulable=False),
            Task("rescore", "Neu bewerten", "Signale aktualisieren und Score neu berechnen.", rescore,
                 [Param("product_id", "Produkt (leer = alle)", "product")]),
        ]


# ---------------------------------------------------------------------- Trend Agent
COMMERCE_HINTS = {"kaufen", "angebot", "deal", "sale", "rabatt", "gadget", "geschenk", "gift", "black friday",
                  "cyber monday", "trend", "viral", "haul", "amazon", "temu", "shein", "lidl", "aldi", "ikea"}


def _commerce_relevant(keyword: str) -> bool:
    k = keyword.lower()
    if any(h in k for h in COMMERCE_HINTS):
        return True
    return any(w in k for words, *_ in PROFILES.values() for w in words if len(w) > 3)


def scan_trends(ctx, geos: list | str = "DE,AT,CH,US,GB") -> dict:
    session = ctx.session
    geo_list = [g.strip().upper() for g in (geos.split(",") if isinstance(geos, str) else geos) if g.strip()]
    total, relevant = 0, 0
    for geo in geo_list:
        try:
            items = google_daily_trends(geo)
        except Exception as exc:
            ctx.log(f"Google Trends {geo}: {exc}")
            continue
        for old in session.exec(select(Trend).where(Trend.geo == geo, Trend.source == "google_trends_rss")).all():
            session.delete(old)
        for it in items:
            rel = _commerce_relevant(it["keyword"])
            relevant += rel
            session.add(Trend(keyword=it["keyword"], geo=geo, traffic=it["traffic"], url=it["url"], news=it["news"],
                              commerce_relevant=rel))
        total += len(items)
        session.commit()
        ctx.log(f"{geo}: {len(items)} Trends")
    if is_configured(session, "pinterest"):
        from ..integrations.social import pinterest_trends

        try:
            for t in pinterest_trends(session, geo_list[0], "growing"):
                session.add(Trend(keyword=t["keyword"], geo=geo_list[0], source="pinterest",
                                  traffic=f"{t.get('growth_wow')}% WoW", commerce_relevant=True))
            session.commit()
        except Exception as exc:
            ctx.log(f"Pinterest Trends: {exc}")
    matched = 0
    trends = session.exec(select(Trend)).all()
    for p in session.exec(select(Product).where(Product.status != "rejected")).all():
        kt = tokens(p.keyword or p.title)
        hit = next((t for t in trends if kt & tokens(t.keyword)), None)
        sig = dict(p.signals or {})
        new = {"keyword": hit.keyword, "geo": hit.geo, "traffic": hit.traffic} if hit else None
        if sig.get("google_trends_match") != new:
            sig["google_trends_match"] = new
            p.signals = sig
            session.add(p)
            matched += bool(hit)
    session.commit()
    return {"summary": f"{total} Trends aus {len(geo_list)} Ländern, {relevant} mit Shopping-Bezug, "
                       f"{matched} Produkt-Treffer", "geos": geo_list}


def keyword_interest(ctx, keyword: str, lang: str = "de") -> dict:
    data = wikipedia_interest(keyword, lang)
    if not data:
        return {"summary": f"Kein Wikipedia-Artikel zu „{keyword}“ – keine Interessensdaten", "data": None}
    return {"summary": f"{data['article']}: Ø {int(data['avg_last3'])} Aufrufe/Monat, Trend {data['trend_pct']:+.0f} %",
            "data": data}


@register
class TrendAgent(Agent):
    key = "trend"
    name = "Trend Agent"
    role = "Erkennt neue Suchtrends je Land und verknüpft sie mit Produkten."
    data_access = ["Google Trends RSS", "Wikipedia-Interesse", "Pinterest Trends (mit Zugang)", "Produkte (lesen)"]
    icon = "trending-up"

    def define_tasks(self):
        return [
            Task("scan", "Trends scannen", "Aktuelle Trends je Land abrufen und Produkten zuordnen.", scan_trends,
                 [Param("geos", "Länder (kommagetrennt)", "string", "DE,AT,CH,US,GB")]),
            Task("interest", "Keyword-Interesse", "15-Monats-Interesse eines Begriffs (Wikipedia).", keyword_interest,
                 [Param("keyword", "Keyword", required=True), Param("lang", "Sprache", "string", "de")],
                 schedulable=False),
        ]
