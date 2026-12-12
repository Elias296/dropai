"""Shop Agent, Design Agent, Marketing Agent, Video Agent."""
from __future__ import annotations

from collections import defaultdict
from datetime import timedelta

from sqlmodel import select

from ..models import (
    ContentPost,
    Order,
    Product,
    Store,
    StoreProduct,
    Trend,
    VisitEvent,
    utcnow,
)
from ..services import finance
from ..services.branding import build_brand, name_ideas, palette
from ..services.content import (
    ANGLES,
    PLATFORM_SPECS,
    legal_drafts,
    product_copy,
    slugify,
    social_post,
    store_pages,
)
from ..services.media import creative, media_url, render_video
from .base import Agent, Param, Task, register


def _ids(value) -> list[int]:
    if value in (None, ""):
        return []
    if isinstance(value, (list, tuple)):
        return [int(v) for v in value]
    return [int(v) for v in str(value).split(",") if v.strip()]


def _shipping_range(products: list[Product]) -> str:
    mins = [p.shipping_days_min for p in products if p.shipping_days_min]
    maxs = [p.shipping_days_max for p in products if p.shipping_days_max]
    return f"{min(mins)}–{max(maxs)}" if mins and maxs else "auf der Produktseite angegebene"


# ====================================================================== Shop
def create_store(ctx, niche: str, name: str = "", language: str = "de", platform: str = "own") -> dict:
    session, cfg = ctx.session, ctx.cfg
    if not name:
        name = name_ideas(niche, 4, check_domains=False)[0]["name"]
    slug = base = slugify(name)
    i = 2
    while session.exec(select(Store).where(Store.slug == slug)).first():
        slug, i = f"{base}-{i}", i + 1
    approved = session.exec(select(Product).where(Product.status.in_(["approved", "listed"]))).all()
    pages = store_pages(session, name, niche, language, _shipping_range(approved))
    ctx.used(pages["generated_by"])
    store = Store(name=name, slug=slug, platform=platform, niche=niche, language=language,
                  brand=build_brand(name, niche, pages.get("tagline", "")),
                  pages={k: pages[k] for k in ("hero_headline", "hero_subline", "about", "categories", "tagline")},
                  faq=pages["faq"], legal=legal_drafts(cfg["business"], language), generated_by=pages["generated_by"])
    session.add(store)
    session.commit()
    session.refresh(store)
    return {"summary": f"Shop „{name}“ angelegt ({platform}). Rechtstexte sind Entwürfe und müssen geprüft werden.",
            "store_id": store.id, "slug": slug}


def add_products(ctx, store_id: int, product_ids: str | list = "") -> dict:
    session, cfg = ctx.session, ctx.cfg
    store = session.get(Store, int(store_id))
    ids = _ids(product_ids) or [p.id for p in session.exec(select(Product).where(Product.status == "approved")).all()]
    added, skipped = 0, []
    cats = store.pages.get("categories") or ["Shop"]
    for pid in ids:
        p = session.get(Product, pid)
        if not p or p.status in ("blocked", "rejected"):
            skipped.append(pid)
            continue
        if session.exec(select(StoreProduct).where(StoreProduct.store_id == store.id,
                                                   StoreProduct.product_id == p.id)).first():
            continue
        copy = product_copy(session, p, store.language, store.name)
        ctx.used(copy["generated_by"])
        if p.target_price:
            price = p.target_price
        elif p.purchase_price is not None:
            price = finance.suggested_price(p.purchase_price, p.shipping_cost or 0, cfg)
        else:
            skipped.append(pid)
            ctx.log(f"{p.title[:40]}: kein Einkaufspreis – übersprungen")
            continue
        slug = copy["slug"]
        if session.exec(select(StoreProduct).where(StoreProduct.store_id == store.id, StoreProduct.slug == slug)).first():
            slug = f"{slug}-{p.id}"
        images = [u for u in ([p.image_url] + list(p.images or [])) if u]
        session.add(StoreProduct(store_id=store.id, product_id=p.id, slug=slug, title=copy["title"],
                                 description=copy["description"], bullets=copy["bullets"], price=price,
                                 category=cats[added % len(cats)], seo_title=copy["seo_title"],
                                 seo_description=copy["seo_description"], images=list(dict.fromkeys(images)),
                                 generated_by=copy["generated_by"]))
        p.status = "listed"
        session.add(p)
        session.commit()
        added += 1
    return {"summary": f"{added} Produkte zum Shop hinzugefügt" + (f", {len(skipped)} übersprungen" if skipped else ""),
            "skipped": skipped}


def seo_audit(ctx, store_id: int) -> dict:
    session, cfg = ctx.session, ctx.cfg
    store = session.get(Store, int(store_id))
    findings = []
    sps = session.exec(select(StoreProduct).where(StoreProduct.store_id == store.id)).all()
    titles = defaultdict(int)
    for sp in sps:
        titles[sp.title.lower()] += 1
        if not 20 <= len(sp.seo_title) <= 60:
            findings.append({"item": sp.title, "issue": f"SEO-Titel {len(sp.seo_title)} Zeichen", "fix": "20–60 Zeichen"})
        if not 70 <= len(sp.seo_description) <= 155:
            findings.append({"item": sp.title, "issue": f"Meta-Beschreibung {len(sp.seo_description)} Zeichen",
                             "fix": "70–155 Zeichen mit Nutzen + Lieferzeit"})
        if not sp.images:
            findings.append({"item": sp.title, "issue": "Kein Produktbild", "fix": "Lieferantenbild oder Creative ergänzen"})
        if len(sp.description) < 150:
            findings.append({"item": sp.title, "issue": "Beschreibung sehr kurz", "fix": "Mind. 150 Zeichen, Fakten"})
    findings += [{"item": t, "issue": "Doppelter Produkttitel", "fix": "Titel unterscheiden"} for t, n in titles.items() if n > 1]
    if not store.legal_reviewed:
        findings.append({"item": "Rechtstexte", "issue": "Nicht geprüft", "fix": "Prüfen lassen, dann als geprüft markieren"})
    for k, label in (("legal_name", "Name/Firma"), ("address", "Anschrift"), ("email", "E-Mail")):
        if not cfg["business"].get(k):
            findings.append({"item": "Impressum", "issue": f"{label} fehlt", "fix": "Settings → Unternehmen"})
    if not store.faq:
        findings.append({"item": "FAQ", "issue": "Keine FAQ", "fix": "FAQ generieren"})
    return {"summary": f"{len(findings)} Optimierungen für „{store.name}“ gefunden", "findings": findings}


def request_sync(ctx, store_id: int) -> dict:
    session = ctx.session
    store = session.get(Store, int(store_id))
    if store.platform == "own":
        return {"summary": "Eigener Shop – keine Synchronisierung nötig"}
    n = 0
    for sp in session.exec(select(StoreProduct).where(StoreProduct.store_id == store.id, StoreProduct.external_id == "")):
        ctx.request_action("store.sync_product", f"„{sp.title[:40]}“ → {store.platform}", {"store_product_id": sp.id})
        n += 1
    return {"summary": f"{n} Produkte zur Übertragung vorgelegt"}


@register
class ShopAgent(Agent):
    key = "shop"
    name = "Shop Agent"
    role = "Erstellt und optimiert Shops: Marke, Seiten, Produktseiten, FAQ, SEO, Rechtstext-Entwürfe."
    data_access = ["Produkte (freigegebene)", "Shops & Shop-Produkte", "Unternehmensdaten (Impressum)", "Shopify/WooCommerce"]
    icon = "store"

    def define_tasks(self):
        return [
            Task("create_store", "Shop erstellen", "Marke, Startseite, FAQ, Rechtstext-Entwürfe generieren.",
                 create_store, [Param("niche", "Nische", required=True), Param("name", "Name (optional)"),
                                Param("language", "Sprache", "string", "de"),
                                Param("platform", "Plattform (own/shopify/woocommerce)", "string", "own")],
                 schedulable=False),
            Task("add_products", "Produkte hinzufügen", "Produktseiten mit Texten, SEO und Preis erzeugen.", add_products,
                 [Param("store_id", "Shop", "store", required=True),
                  Param("product_ids", "Produkt-IDs (leer = alle freigegebenen)")], schedulable=False),
            Task("seo_audit", "SEO-Check", "Titel, Meta-Texte, Bilder, Rechtstexte prüfen.", seo_audit,
                 [Param("store_id", "Shop", "store", required=True)]),
            Task("request_sync", "Zu Shopify/Woo übertragen", "Produkte als Entwurf übertragen (Freigabe).",
                 request_sync, [Param("store_id", "Shop", "store", required=True)], schedulable=False),
        ]


# ====================================================================== Design
def brand_ideas(ctx, niche: str) -> dict:
    ideas = name_ideas(niche, 8, check_domains=True)
    pal = palette(niche)
    return {"summary": f"{len(ideas)} Namensideen für „{niche}“ (Domain-Check via RDAP, Markenprüfung manuell)",
            "ideas": ideas, "palette": pal, "logo_svg": build_brand(ideas[0]["name"], niche)["logo_svg"]}


def product_creatives(ctx, product_id: int, store_id: int | None = None) -> dict:
    session = ctx.session
    p = session.get(Product, int(product_id))
    store = session.get(Store, int(store_id)) if store_id else session.exec(select(Store)).first()
    pal = store.brand["palette"] if store else palette(p.category or p.title)
    brand = store.name if store else ""
    sp = session.exec(select(StoreProduct).where(StoreProduct.product_id == p.id)).first()
    price = f"{sp.price:.2f} €".replace(".", ",") if sp else ""
    out = {}
    for fmt in ("square", "story", "pin"):
        path = creative(p.image_url, pal, p.title[:60], f"Lieferzeit {p.shipping_days_min}–{p.shipping_days_max} Tage"
                        if p.shipping_days_max else "", f"Jetzt ansehen {price}".strip(), fmt, brand)
        out[fmt] = media_url(path)
    if sp:
        sp.images = list(dict.fromkeys(sp.images + [out["square"]]))
        session.add(sp)
        session.commit()
    return {"summary": f"3 Creatives für „{p.title[:40]}“ erstellt", "images": out}


@register
class DesignAgent(Agent):
    key = "design"
    name = "Design Agent"
    role = "Erstellt Markennamen, Farbpaletten (WCAG-geprüft), Logos und Produkt-Creatives."
    data_access = ["Produktbilder", "Marken-Einstellungen", "RDAP-Domaincheck"]
    icon = "palette"

    def define_tasks(self):
        return [
            Task("brand_ideas", "Markenideen", "Namen, Domain-Check, Palette und Logo.", brand_ideas,
                 [Param("niche", "Nische", required=True)], schedulable=False),
            Task("creatives", "Produkt-Creatives", "Bilder für Feed, Story und Pinterest.", product_creatives,
                 [Param("product_id", "Produkt", "product", required=True), Param("store_id", "Shop", "store")],
                 schedulable=False),
        ]


# ====================================================================== Marketing
POST_HOURS = {"tiktok": 19, "instagram_reels": 18, "youtube_shorts": 17, "pinterest": 20, "facebook": 12}


def plan_campaign(ctx, product_id: int, store_id: int | None = None, platforms: str = "tiktok,instagram_reels,"
                  "youtube_shorts,pinterest,facebook", days: int = 7, variants: int = 2, language: str = "de") -> dict:
    session = ctx.session
    p = session.get(Product, int(product_id))
    if not p or p.status in ("blocked", "rejected"):
        return {"summary": "Produkt fehlt oder ist gesperrt – keine Werbung"}
    store = session.get(Store, int(store_id)) if store_id else session.exec(select(Store)).first()
    plats = [x.strip() for x in (platforms.split(",") if isinstance(platforms, str) else platforms) if x.strip()]
    yt_tags = ((p.signals or {}).get("youtube") or {}).get("top_tags", [])[:4]
    trend_tags = [t.keyword for t in session.exec(select(Trend).where(Trend.commerce_relevant == True)).all()  # noqa: E712
                  if set(t.keyword.lower().split()) & set((p.keyword or p.title).lower().split())][:2]
    tags = [t.replace(" ", "") for t in yt_tags + trend_tags]
    angles = list(ANGLES)
    campaign = f"{p.keyword or p.title[:20]}-{utcnow():%m%d}"
    start = (utcnow() + timedelta(days=1)).replace(minute=0, second=0, microsecond=0)
    created = 0
    for pi, plat in enumerate(plats):
        if plat not in PLATFORM_SPECS:
            continue
        for v in range(int(variants)):
            angle = angles[(pi + v) % len(angles)]
            content = social_post(session, p, plat, angle, language, store.name if store else "", tags)
            ctx.used(content["generated_by"])
            day = (pi * int(variants) + v) % max(int(days), 1)
            post = ContentPost(product_id=p.id, store_id=store.id if store else None, campaign=campaign, platform=plat,
                               kind=PLATFORM_SPECS[plat]["kind"], variant=chr(65 + v), angle=angle,
                               hook=content["hook"], script=content["scenes"], caption=content["caption"],
                               hashtags=content["hashtags"], hashtag_sources=content["hashtag_sources"],
                               compliance=content["compliance"], generated_by=content["generated_by"],
                               scheduled_for=start.replace(hour=POST_HOURS.get(plat, 18)) + timedelta(days=day))
            session.add(post)
            session.commit()
            session.refresh(post)
            post.utm_content = f"post{post.id}"
            session.add(post)
            session.commit()
            created += 1
    return {"summary": f"Kampagne „{campaign}“: {created} Beiträge über {days} Tage geplant (A/B-Varianten). "
                       "Posting-Zeiten sind Startwerte – durch eigene Daten ersetzen.", "campaign": campaign}


def create_images(ctx, campaign: str = "") -> dict:
    session = ctx.session
    q = select(ContentPost).where(ContentPost.kind.in_(["pin", "image"]), ContentPost.media_path == "")
    if campaign:
        q = q.where(ContentPost.campaign == campaign)
    n = 0
    for post in session.exec(q).all():
        p = session.get(Product, post.product_id)
        store = session.get(Store, post.store_id) if post.store_id else None
        pal = store.brand["palette"] if store else palette(p.category)
        fmt = "pin" if post.kind == "pin" else "square"
        path = creative(p.image_url, pal, post.hook, "", "Mehr im Shop", fmt, store.name if store else "")
        post.media_path, post.media_kind = media_url(path), "image"
        session.add(post)
        session.commit()
        n += 1
    return {"summary": f"{n} Bilder für Pins/Posts erzeugt"}


def analyze_performance(ctx) -> dict:
    session = ctx.session
    posts = session.exec(select(ContentPost).where(ContentPost.status.in_(["published", "exported"]))).all()
    visits = defaultdict(int)
    for ev in session.exec(select(VisitEvent).where(VisitEvent.utm_content != "")).all():
        visits[ev.utm_content] += 1
    orders = defaultdict(int)
    for o in session.exec(select(Order)).all():
        if (o.utm or {}).get("utm_content"):
            orders[o.utm["utm_content"]] += 1
    groups: dict[str, dict] = defaultdict(lambda: {"posts": 0, "impressions": 0, "clicks": 0, "visits": 0, "orders": 0})
    for post in posts:
        m = post.metrics or {}
        for key in (f"platform:{post.platform}", f"angle:{post.angle}", f"variant:{post.variant}"):
            g = groups[key]
            g["posts"] += 1
            g["impressions"] += int(m.get("impressions") or m.get("views") or 0)
            g["clicks"] += int(m.get("clicks") or 0)
            g["visits"] += visits.get(post.utm_content, 0)
            g["orders"] += orders.get(post.utm_content, 0)
    rows = []
    for key, g in groups.items():
        dim, val = key.split(":", 1)
        ctr = g["clicks"] / g["impressions"] * 100 if g["impressions"] else None
        rows.append({"dimension": dim, "value": val, **g, "ctr_pct": round(ctr, 2) if ctr is not None else None,
                     "enough_data": g["impressions"] >= 500 or g["visits"] >= 30})
    insights = []
    for dim in ("angle", "platform"):
        cands = [r for r in rows if r["dimension"] == dim and r["enough_data"]]
        if len(cands) >= 2:
            best = max(cands, key=lambda r: (r["visits"], r["ctr_pct"] or 0))
            insights.append(f"Bester {dim}: {best['value']} ({best['visits']} Shop-Besuche, CTR {best['ctr_pct']} %)")
    if not insights:
        insights.append("Noch zu wenig Daten für belastbare Schlüsse (≥500 Impressionen oder ≥30 Besuche je Gruppe). "
                        "Metriken nach dem Posten im Marketing Studio eintragen.")
    return {"summary": insights[0], "rows": rows, "insights": insights}


def request_publish(ctx, post_id: int) -> dict:
    post = ctx.session.get(ContentPost, int(post_id))
    if post.status == "published":
        return {"summary": "Bereits veröffentlicht"}
    post.status = "awaiting_approval"
    ctx.session.add(post)
    ctx.session.commit()
    a = ctx.request_action("social.publish", f"{PLATFORM_SPECS[post.platform]['label']}: {post.hook[:50]}",
                           {"post_id": post.id})
    return {"summary": f"Veröffentlichung angefragt ({a.status})", "action_id": a.id}


@register
class MarketingAgent(Agent):
    key = "marketing"
    name = "Marketing Agent"
    role = "Plant organische Kampagnen, schreibt Skripte, Captions & Hashtags, testet Varianten, analysiert Ergebnisse."
    data_access = ["Produkte & Shop", "Trend-Daten", "Beitrags-Metriken", "Shop-Besuche (UTM)"]
    icon = "megaphone"

    def define_tasks(self):
        return [
            Task("plan_campaign", "Kampagne planen", "Content-Kalender mit A/B-Varianten für alle Plattformen.",
                 plan_campaign, [Param("product_id", "Produkt", "product", required=True),
                                 Param("store_id", "Shop", "store"),
                                 Param("platforms", "Plattformen", "string",
                                       "tiktok,instagram_reels,youtube_shorts,pinterest,facebook"),
                                 Param("days", "Tage", "number", 7), Param("variants", "Varianten je Plattform", "number", 2),
                                 Param("language", "Sprache", "string", "de")], schedulable=False),
            Task("create_images", "Bilder erzeugen", "Pins und Feed-Bilder rendern.", create_images,
                 [Param("campaign", "Kampagne (leer = alle)")]),
            Task("analyze", "Performance analysieren", "Erfolgreiche Plattformen/Hooks erkennen.", analyze_performance),
            Task("request_publish", "Veröffentlichen anfragen", "Beitrag zur Freigabe vorlegen.", request_publish,
                 [Param("post_id", "Beitrag", "post", required=True)], schedulable=False),
        ]


# ====================================================================== Video
def render_post(ctx, post_id: int) -> dict:
    session = ctx.session
    post = session.get(ContentPost, int(post_id))
    p = session.get(Product, post.product_id)
    store = session.get(Store, post.store_id) if post.store_id else None
    pal = store.brand["palette"] if store else palette(p.category)
    urls = [u for u in [p.image_url] + list(p.images or []) if u]
    path = render_video(post.id, post.hook, post.script, urls, pal, store.name if store else "")
    post.media_path, post.media_kind = media_url(path), "video"
    session.add(post)
    session.commit()
    return {"summary": f"Video für Beitrag #{post.id} gerendert", "media": post.media_path}


def render_pending(ctx, limit: int = 5) -> dict:
    posts = ctx.session.exec(select(ContentPost).where(ContentPost.kind == "video", ContentPost.media_path == "")
                             .limit(int(limit))).all()
    done = 0
    for post in posts:
        try:
            render_post(ctx, post.id)
            done += 1
        except Exception as exc:
            ctx.log(f"Beitrag {post.id}: {exc}")
    return {"summary": f"{done}/{len(posts)} Videos gerendert"}


@register
class VideoAgent(Agent):
    key = "video"
    name = "Video Agent"
    role = "Rendert vertikale Kurzvideos (1080×1920) aus Skript und Produktbildern mit FFmpeg."
    data_access = ["Beiträge (Skripte)", "Produktbilder", "Markenfarben"]
    icon = "clapperboard"

    def define_tasks(self):
        return [
            Task("render", "Video rendern", "Ein Video für einen Beitrag erzeugen.", render_post,
                 [Param("post_id", "Beitrag", "post", required=True)], schedulable=False),
            Task("render_pending", "Offene Videos rendern", "Alle Video-Beiträge ohne Medium rendern.", render_pending,
                 [Param("limit", "Max. Anzahl", "number", 5)]),
        ]


