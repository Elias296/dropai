"""Honest status of every external integration.

implementation:
  live_tested            – verified against the real service during development
  code_complete_untested – implemented per official docs, needs your credentials to verify
  not_available          – no permitted programmatic access (no scraping); manual workflow instead
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Callable

from sqlmodel import Session, select

from ..models import Secret, utcnow
from ..security import get_secret, mask, secret_names_present


@dataclass
class Cred:
    name: str
    label: str
    secret: bool = True


@dataclass
class Integration:
    key: str
    name: str
    category: str  # research | supplier | marketing | shop | payment | email | ai
    purpose: str
    implementation: str
    creds: list[Cred] = field(default_factory=list)
    docs_url: str = ""
    notes: str = ""
    cost: str = "kostenlos"
    test: Callable[[Session], str] | None = None


def _lazy(module: str, fn: str) -> Callable[[Session], str]:
    def call(session: Session) -> str:
        mod = __import__(f"app.integrations.{module}", fromlist=[fn])
        return getattr(mod, fn)(session)

    return call


def _public_test(session: Session) -> str:
    from .public_data import google_daily_trends

    return f"{len(google_daily_trends('DE'))} Trends abgerufen"


INTEGRATIONS: list[Integration] = [
    Integration("google_trends", "Google Trends (Trending-RSS)", "research",
                "Tagesaktuelle Suchtrends je Land (Trend Agent)", "live_tested",
                docs_url="https://trends.google.com/trending",
                notes="Offizieller RSS-Feed, ohne Schlüssel. Keyword-Zeitreihen gibt es nur über die "
                      "Google Trends API (Alpha, Zugang auf Antrag) – nicht implementiert.",
                test=_public_test),
    Integration("wikipedia", "Wikimedia Pageviews", "research",
                "Interesse an Produktbegriffen über 15 Monate (Nachfrage & Wachstum)", "live_tested",
                docs_url="https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/",
                notes="Ohne Schlüssel. Misst Informationsinteresse, nicht Verkäufe."),
    Integration("ecb", "EZB-Wechselkurse", "research", "Umrechnung USD/CNY → EUR", "live_tested",
                docs_url="https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/"),
    Integration("rdap", "RDAP Domain-Check", "research", "Verfügbarkeit von Markennamen-Domains", "live_tested"),
    Integration("cj", "CJdropshipping API", "supplier",
                "Produktsuche, Einkaufspreise, Lager, Frachtkosten, Bestellungen, Tracking",
                "code_complete_untested",
                [Cred("cj_api_key", "API Key")],
                docs_url="https://developers.cjdropshipping.com/en/api/api2/",
                notes="Kostenloses Konto. Endpunkt live erreichbar (Auth antwortet), Funktionen brauchen deinen Key. "
                      "Bestellungen werden mit payType=3 nur angelegt – bezahlt wird von dir im CJ-Dashboard.",
                test=_lazy("cj", "test_connection")),
    Integration("aliexpress", "AliExpress Open Platform", "supplier",
                "Produktsuche inkl. von AliExpress gemeldeter 30-Tage-Verkäufe", "code_complete_untested",
                [Cred("aliexpress_app_key", "App Key", False), Cred("aliexpress_app_secret", "App Secret"),
                 Cred("aliexpress_tracking_id", "Tracking ID", False)],
                docs_url="https://openservice.aliexpress.com/",
                notes="App muss von AliExpress freigegeben werden (Affiliate-Programm)."),
    Integration("ebay", "eBay Browse API", "research",
                "Anzahl aktiver Angebote (Konkurrenz) und Marktpreis-Spanne", "code_complete_untested",
                [Cred("ebay_client_id", "App ID (Client ID)", False), Cred("ebay_client_secret", "Cert ID (Client Secret)")],
                docs_url="https://developer.ebay.com/api-docs/buy/browse/overview.html",
                notes="Kostenloses Developer-Konto. Liefert keine Verkaufszahlen.",
                test=_lazy("marketplaces", "ebay_test")),
    Integration("youtube", "YouTube Data API v3", "research",
                "Video-Anzahl, Aufrufe und Tags zu einem Produkt (Werbepotenzial, Hashtags)",
                "code_complete_untested", [Cred("youtube_api_key", "API Key")],
                docs_url="https://developers.google.com/youtube/v3", cost="kostenlos (10.000 Einheiten/Tag)",
                test=_lazy("marketplaces", "youtube_test")),
    Integration("pinterest", "Pinterest API v5", "marketing",
                "Pins veröffentlichen, Pinterest Trends abrufen", "code_complete_untested",
                [Cred("pinterest_access_token", "Access Token"), Cred("pinterest_board_id", "Board ID", False)],
                docs_url="https://developers.pinterest.com/docs/api/v5/",
                notes="Trends-Endpunkt erfordert freigegebenen App-Zugang."),
    Integration("meta", "Facebook & Instagram Graph API", "marketing",
                "Beiträge auf Facebook-Seite und Instagram Business veröffentlichen", "code_complete_untested",
                [Cred("meta_page_id", "Facebook Page ID", False), Cred("meta_page_token", "Page Access Token"),
                 Cred("instagram_user_id", "Instagram Business User ID", False)],
                docs_url="https://developers.facebook.com/docs/instagram-platform/content-publishing",
                notes="Instagram braucht öffentlich erreichbare Bild-URLs (DROPAI_PUBLIC_BASE_URL). "
                      "Instagram-Trenddaten: kein erlaubter Zugriff ohne Business-Konto → nicht implementiert."),
    Integration("youtube_upload", "YouTube Shorts Upload", "marketing", "Shorts hochladen",
                "code_complete_untested",
                [Cred("youtube_oauth_client_id", "OAuth Client ID", False),
                 Cred("youtube_oauth_client_secret", "OAuth Client Secret"),
                 Cred("youtube_refresh_token", "Refresh Token")],
                docs_url="https://developers.google.com/youtube/v3/guides/uploading_a_video",
                notes="Uploads über unverifizierte API-Projekte bleiben von YouTube ggf. privat, bis das Projekt geprüft ist."),
    Integration("tiktok", "TikTok", "marketing", "Trends & Veröffentlichung", "not_available",
                docs_url="https://developers.tiktok.com/doc/content-posting-api-get-started",
                notes="Keine öffentliche Daten-API (Research API nur für Forschende). Content Posting API "
                      "erfordert App-Audit. DropAI erstellt Video + Caption als Export-Paket zum manuellen Posten."),
    Integration("amazon", "Amazon", "research", "Preise & Bestseller", "not_available",
                docs_url="https://affiliate-program.amazon.com/help/node/topic/GZH32YX29UH5CDNR",
                notes="Product Advertising API nur mit Associates-Konto mit qualifizierten Verkäufen. "
                      "Kein Scraping. Preise können manuell erfasst werden."),
    Integration("shopify", "Shopify Admin API", "shop", "Produkte als Entwurf anlegen, Bestellungen per Webhook",
                "code_complete_untested",
                [Cred("shopify_store_domain", "Shop-Domain (xyz.myshopify.com)", False),
                 Cred("shopify_admin_token", "Admin API Access Token"),
                 Cred("shopify_webhook_secret", "Webhook Secret")],
                docs_url="https://shopify.dev/docs/api/admin-graphql", cost="Shopify-Abo erforderlich",
                test=_lazy("commerce", "shopify_test")),
    Integration("woocommerce", "WooCommerce REST API", "shop",
                "Produkte als Entwurf anlegen, Bestellungen per Webhook", "code_complete_untested",
                [Cred("woocommerce_url", "Shop-URL", False), Cred("woocommerce_consumer_key", "Consumer Key"),
                 Cred("woocommerce_consumer_secret", "Consumer Secret"),
                 Cred("woocommerce_webhook_secret", "Webhook Secret")],
                docs_url="https://woocommerce.github.io/woocommerce-rest-api-docs/", cost="Hosting nötig",
                test=_lazy("commerce", "woo_test")),
    Integration("stripe", "Stripe Checkout", "payment", "Zahlungen im eigenen Shop, Rückerstattungen",
                "code_complete_untested",
                [Cred("stripe_secret_key", "Secret Key (sk_test_… zum Testen)"),
                 Cred("stripe_webhook_secret", "Webhook Signing Secret")],
                docs_url="https://docs.stripe.com/payments/checkout", cost="Gebühr pro Zahlung",
                test=_lazy("commerce", "stripe_test")),
    Integration("smtp", "E-Mail Versand (SMTP)", "email", "Bestellbestätigungen & Support-Antworten",
                "code_complete_untested",
                [Cred("smtp_host", "SMTP Host", False), Cred("smtp_port", "Port (587/465)", False),
                 Cred("smtp_user", "Benutzer", False), Cred("smtp_password", "Passwort"),
                 Cred("smtp_from", "Absender", False)],
                test=_lazy("mailer", "smtp_test")),
    Integration("imap", "E-Mail Posteingang (IMAP)", "email", "Kundenanfragen als Tickets importieren",
                "code_complete_untested",
                [Cred("imap_host", "IMAP Host", False), Cred("imap_user", "Benutzer", False),
                 Cred("imap_password", "Passwort")]),
    Integration("openai_compatible", "OpenAI-kompatible API", "ai",
                "Alternative zu Ollama (z. B. LM Studio, OpenRouter, Groq)", "code_complete_untested",
                [Cred("openai_api_key", "API Key")], cost="je nach Anbieter",
                notes="Basis-URL und Modell in Settings → KI einstellen."),
]

BY_KEY = {i.key: i for i in INTEGRATIONS}


def integration_status(session: Session) -> list[dict]:
    present = secret_names_present(session)
    rows = {s.name: s for s in session.exec(select(Secret)).all()}
    out = []
    for integ in INTEGRATIONS:
        if integ.implementation == "not_available":
            status = "not_available"
        elif not integ.creds:
            status = "live"
        else:
            required = [c.name for c in integ.creds if not c.name.endswith(("webhook_secret", "tracking_id"))]
            status = "configured" if all(n in present for n in required) else "needs_key"
        test_rows = [rows[c.name] for c in integ.creds if c.name in rows]
        last = max(test_rows, key=lambda r: r.last_test_at or utcnow().replace(year=2000)) if test_rows else None
        creds = []
        for c in integ.creds:
            val = get_secret(session, c.name) if c.name in present else ""
            creds.append({"name": c.name, "label": c.label, "secret": c.secret, "set": bool(val),
                          "preview": mask(val) if c.secret else val})
        d = asdict(integ)
        d.pop("test")
        d.update(status=status, creds=creds, testable=integ.test is not None,
                 last_test_ok=last.last_test_ok if last else None,
                 last_test_message=last.last_test_message if last else "")
        out.append(d)
    return out


def run_test(session: Session, key: str) -> dict:
    integ = BY_KEY[key]
    if not integ.test:
        return {"ok": False, "message": "Kein Verbindungstest verfügbar"}
    try:
        msg, ok = integ.test(session), True
    except Exception as exc:  # report every failure to the user
        msg, ok = str(exc), False
    for c in integ.creds:
        row = session.get(Secret, c.name)
        if row:
            row.last_test_ok, row.last_test_message, row.last_test_at = ok, msg[:500], utcnow()
            session.add(row)
    session.commit()
    return {"ok": ok, "message": msg}


def is_configured(session: Session, key: str) -> bool:
    integ = BY_KEY[key]
    present = secret_names_present(session)
    required = [c.name for c in integ.creds if not c.name.endswith(("webhook_secret", "tracking_id"))]
    return all(n in present for n in required)
