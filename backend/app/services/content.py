"""Text generation for shop, marketing and support.

Every function tries the configured LLM first and falls back to a fact-based
template. The result always carries ``generated_by`` (LLM id or "template").
Only facts passed in are used: no invented reviews, numbers or promises.
"""
from __future__ import annotations

import re
import unicodedata
from html import escape

from sqlmodel import Session

from ..llm import generate, generate_json
from .compliance import check_marketing_text

PLATFORM_SPECS = {
    "tiktok": {"label": "TikTok", "kind": "video", "len": "15–30 s", "tags": 5},
    "instagram_reels": {"label": "Instagram Reels", "kind": "video", "len": "15–30 s", "tags": 8},
    "youtube_shorts": {"label": "YouTube Shorts", "kind": "video", "len": "20–45 s", "tags": 5},
    "pinterest": {"label": "Pinterest", "kind": "pin", "len": "Bild 2:3", "tags": 6},
    "facebook": {"label": "Facebook", "kind": "image", "len": "Bild 1:1", "tags": 3},
}
ANGLES = {
    "problem_solution": {"de": "Problem → Lösung", "en": "Problem → solution"},
    "demo": {"de": "Produkt-Demo", "en": "Product demo"},
    "how_to": {"de": "Anleitung / Tipp", "en": "How-to / tip"},
    "unboxing": {"de": "Unboxing ehrlich", "en": "Honest unboxing"},
}


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.replace("ß", "ss")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "item"


def _clean(html_or_text: str, limit: int = 600) -> str:
    txt = re.sub(r"<[^>]+>", " ", html_or_text or "")
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt[:limit]


def _facts(p) -> dict:
    return {
        "title": p.title,
        "category": p.category,
        "supplier_description": _clean(p.description, 800),
        "shipping_days": f"{p.shipping_days_min}–{p.shipping_days_max}" if p.shipping_days_max else "unbekannt",
    }


# --------------------------------------------------------------------- product page
def product_copy(session: Session, p, lang: str = "de", brand_name: str = "") -> dict:
    facts = _facts(p)
    data, provider = generate_json(
        session,
        "You are an e-commerce copywriter for an EU web shop. Write honest, concrete copy.",
        f"Language: {lang}. Product facts (only use these): {facts}. Brand: {brand_name}.\n"
        "Return JSON with keys: title (max 70 chars, no brand names of others), description "
        "(2 short paragraphs), bullets (4 factual bullet points from the facts), seo_title (max 60 chars), "
        "seo_description (max 155 chars).",
    )
    if data and data.get("description"):
        out = {k: data.get(k, "") for k in ("title", "description", "bullets", "seo_title", "seo_description")}
        if not isinstance(out["bullets"], list):
            out["bullets"] = [str(out["bullets"])]
    else:
        provider = "template"
        name = re.sub(r"\s+", " ", p.title).strip()[:70]
        desc_src = facts["supplier_description"]
        if lang == "de":
            description = (f"{name} – ausgewählt für den Alltag. "
                           + (f"Produktdetails laut Hersteller: {desc_src[:300]}" if desc_src
                              else "Alle technischen Details findest du in der Produktbeschreibung des Herstellers.")
                           + f"\n\nVersand: voraussichtlich {facts['shipping_days']} Werktage laut Lieferant.")
            bullets = [f"Kategorie: {p.category or 'Allgemein'}", f"Lieferzeit laut Lieferant: {facts['shipping_days']} Werktage",
                       "14 Tage gesetzliches Widerrufsrecht", "Sichere Zahlung, Sendungsverfolgung per E-Mail"]
            seo_desc = f"{name} online bestellen. Lieferzeit {facts['shipping_days']} Werktage, 14 Tage Widerrufsrecht."
        else:
            description = (f"{name} – picked for everyday use. "
                           + (f"Manufacturer details: {desc_src[:300]}" if desc_src else "")
                           + f"\n\nShipping: estimated {facts['shipping_days']} business days according to the supplier.")
            bullets = [f"Category: {p.category or 'General'}", f"Supplier delivery time: {facts['shipping_days']} business days",
                       "14-day right of withdrawal (EU)", "Secure checkout, tracking by e-mail"]
            seo_desc = f"Order {name} online. Delivery {facts['shipping_days']} business days, 14-day returns."
        out = {"title": name, "description": description, "bullets": bullets,
               "seo_title": name[:60], "seo_description": seo_desc[:155]}
    out["slug"] = slugify(out["title"])
    out["generated_by"] = provider
    out["compliance"] = check_marketing_text(f"{out['title']} {out['description']} {' '.join(out['bullets'])}")
    return out


# --------------------------------------------------------------------- store pages
def store_pages(session: Session, brand_name: str, niche: str, lang: str, shipping_range: str) -> dict:
    data, provider = generate_json(
        session, "You write homepage copy for a small, honest EU online shop.",
        f"Language: {lang}. Shop name: {brand_name}. Niche: {niche}. Return JSON with keys: tagline "
        "(max 8 words), hero_headline (max 9 words), hero_subline (max 22 words), about (3 sentences, "
        "mention that products ship from partner warehouses), categories (list of 3-5 short category names).",
    )
    if not data or not data.get("hero_headline"):
        provider = "template"
        if lang == "de":
            data = {"tagline": f"Durchdachte Produkte rund um {niche}",
                    "hero_headline": f"{niche.title()} – einfach besser organisiert",
                    "hero_subline": "Ausgewählte Produkte, transparente Lieferzeiten und ehrlicher Service.",
                    "about": (f"{brand_name} ist ein kleiner Online-Shop für {niche}. Wir wählen Produkte gezielt aus "
                              "und versenden sie direkt aus Partnerlagern. Lieferzeiten und Herkunft nennen wir offen "
                              "auf jeder Produktseite."),
                    "categories": ["Empfehlungen", "Neu im Shop", "Zubehör"]}
        else:
            data = {"tagline": f"Thoughtful products for {niche}",
                    "hero_headline": f"{niche.title()}, made simpler",
                    "hero_subline": "Curated products, transparent delivery times and honest service.",
                    "about": (f"{brand_name} is a small online shop for {niche}. We curate every product and ship "
                              "directly from partner warehouses. Delivery times and origin are stated on every page."),
                    "categories": ["New in", "Featured", "Accessories"]}
    data["faq"] = faq(lang, shipping_range)
    data["generated_by"] = provider
    return data


def faq(lang: str, shipping_range: str) -> list[dict]:
    if lang == "de":
        return [
            {"q": "Wie lange dauert die Lieferung?",
             "a": f"Die Lieferzeit steht auf jeder Produktseite. Sie beträgt laut unseren Lieferanten derzeit "
                  f"{shipping_range} Werktage. Verzögerungen (z. B. Zoll) teilen wir dir per E-Mail mit."},
            {"q": "Woher kommen die Produkte?",
             "a": "Wir versenden direkt aus Lagern unserer Partner, teilweise außerhalb der EU. Mögliche Zollgebühren "
                  "sind im Preis enthalten bzw. werden vorab ausgewiesen."},
            {"q": "Kann ich zurückgeben?",
             "a": "Ja, du hast ein 14-tägiges gesetzliches Widerrufsrecht. Details in der Widerrufsbelehrung."},
            {"q": "Wie kann ich meine Bestellung verfolgen?",
             "a": "Sobald die Sendungsnummer vorliegt, schicken wir sie dir. Unter „Bestellung verfolgen“ kannst du "
                  "den Status jederzeit mit Bestellnummer und E-Mail abrufen."},
            {"q": "Welche Zahlungsarten gibt es?", "a": "Die verfügbaren Zahlungsarten siehst du im Checkout."},
            {"q": "Wie erreiche ich euch?", "a": "Über das Kontaktformular oder per E-Mail (siehe Impressum)."},
        ]
    return [
        {"q": "How long does delivery take?",
         "a": f"Delivery time is shown on every product page; our suppliers currently state {shipping_range} "
              "business days. We e-mail you about any delay (e.g. customs)."},
        {"q": "Where do the products ship from?",
         "a": "Directly from partner warehouses, partly outside the EU. Any duties are included or shown before checkout."},
        {"q": "Can I return an item?", "a": "Yes, you have a 14-day statutory right of withdrawal in the EU."},
        {"q": "How do I track my order?", "a": "We e-mail the tracking number as soon as it exists. Use 'Track order'."},
        {"q": "Which payment methods are available?", "a": "Available payment methods are shown at checkout."},
        {"q": "How can I contact you?", "a": "Via the contact form or e-mail (see imprint)."},
    ]


# --------------------------------------------------------------------- legal drafts
def legal_drafts(biz: dict, lang: str = "de") -> dict:
    """Skeleton texts with explicit gaps. MUST be reviewed before publishing."""
    def f(key, label):
        return escape(biz.get(key) or f"[FEHLT: {label}]")

    head = ("ENTWURF – nicht veröffentlichen, bevor die Texte von einer Fachperson oder einem Rechtstext-Dienst "
            "(z. B. IT-Recht Kanzlei, Händlerbund, Trusted Shops, eRecht24) geprüft bzw. ersetzt wurden.")
    return {
        "notice": head,
        "impressum": (f"Angaben gemäß § 5 DDG\n\n{f('legal_name', 'Name/Firma')}\n{f('address', 'ladungsfähige Anschrift')}\n"
                      f"E-Mail: {f('email', 'E-Mail')}\nTelefon: {f('phone', 'Telefon (optional, aber empfohlen)')}\n"
                      f"USt-IdNr.: {f('vat_id', 'USt-IdNr. oder Hinweis Kleinunternehmer')}\n\n"
                      "Verbraucherstreitbeilegung (§ 36 VSBG): [FEHLT: Angabe, ob Teilnahme an Schlichtungsverfahren]"),
        "privacy": ("Datenschutzerklärung (Entwurf)\n\nVerantwortlicher: siehe Impressum.\n\n"
                    "Verarbeitete Daten: Bestelldaten (Name, Anschrift, E-Mail) zur Vertragserfüllung (Art. 6 Abs. 1 lit. b "
                    "DSGVO).\nEmpfänger: Zahlungsdienstleister (z. B. Stripe), E-Mail-Anbieter, Hosting, "
                    "Fulfillment-Partner/Lieferant (Versandadresse) – [FEHLT: Liste und Drittlandtransfer, z. B. China: "
                    "Rechtsgrundlage/Standardvertragsklauseln prüfen].\nShop-Statistik: aggregierte Seitenaufrufe ohne Cookies, "
                    "ohne IP-Speicherung.\nSpeicherdauer: gesetzliche Aufbewahrungsfristen (HGB/AO).\n"
                    "Betroffenenrechte: Auskunft, Berichtigung, Löschung, Einschränkung, Widerspruch, Beschwerde bei der "
                    "Aufsichtsbehörde."),
        "terms": ("AGB (Entwurf)\n\n1. Geltungsbereich\n2. Vertragsschluss\n3. Preise und Versandkosten (inkl. USt., "
                  "bzw. Hinweis § 19 UStG)\n4. Lieferung und Lieferzeiten (wie auf der Produktseite angegeben)\n"
                  "5. Zahlung\n6. Eigentumsvorbehalt\n7. Gewährleistung (gesetzlich)\n8. Widerrufsrecht (siehe "
                  "Widerrufsbelehrung)\n\n[FEHLT: Ausformulierung durch Rechtstext-Dienst]"),
        "withdrawal": ("Widerrufsbelehrung (Entwurf nach Muster Anlage 1 zu Art. 246a § 1 Abs. 2 EGBGB)\n\n"
                       "Widerrufsrecht: Sie haben das Recht, binnen vierzehn Tagen ohne Angabe von Gründen diesen Vertrag "
                       "zu widerrufen. Die Widerrufsfrist beträgt vierzehn Tage ab dem Tag, an dem Sie oder ein von Ihnen "
                       "benannter Dritter, der nicht der Beförderer ist, die Waren in Besitz genommen haben bzw. hat.\n\n"
                       f"Um Ihr Widerrufsrecht auszuüben, müssen Sie uns ({f('legal_name', 'Name')}, {f('address', 'Anschrift')}, "
                       f"{f('email', 'E-Mail')}) mittels einer eindeutigen Erklärung über Ihren Entschluss informieren.\n\n"
                       "[FEHLT: Folgen des Widerrufs, Rücksendeadresse (nicht die des Lieferanten ohne Absprache!), "
                       "Rücksendekosten, Muster-Widerrufsformular]"),
        "shipping": ("Versand & Lieferung (Entwurf)\n\nLiefergebiete: [FEHLT]\nLieferzeiten: wie auf der Produktseite "
                     "angegeben (Angabe des Lieferanten).\nVersandkosten: [FEHLT]\nZoll: [FEHLT: wer trägt Einfuhrabgaben/IOSS]"),
    }


# --------------------------------------------------------------------- social content
def social_post(session: Session, p, platform: str, angle: str, lang: str, brand_name: str,
                trend_tags: list[str]) -> dict:
    spec = PLATFORM_SPECS[platform]
    facts = _facts(p)
    data, provider = generate_json(
        session,
        "You are a short-form social media strategist for organic (unpaid) reach. Honest, no fake claims, "
        "no fake reviews or testimonials, no invented scarcity.",
        f"Language: {lang}. Platform: {spec['label']} ({spec['kind']}, {spec['len']}). Angle: {angle}. "
        f"Brand: {brand_name}. Product facts (only these): {facts}.\nReturn JSON with keys: hook (max 12 words, "
        "first 2 seconds), scenes (list of 3-5 objects with keys 'visual' and 'text_overlay'), caption (max 220 chars, "
        "with a soft call to action), hashtags (list of 6 lowercase hashtags without #).",
    )
    if data and data.get("hook"):
        scenes = data.get("scenes") or []
        hashtags = [h.lstrip("#").lower() for h in (data.get("hashtags") or [])]
        out = {"hook": data["hook"], "scenes": scenes, "caption": data.get("caption", "")}
    else:
        provider = "template"
        name = p.title[:50]
        hooks = {
            "problem_solution": {"de": f"Kennst du das Problem? So löst es {name}", "en": f"Know this problem? Here's how {name} helps"},
            "demo": {"de": f"30 Sekunden mit {name}", "en": f"30 seconds with {name}"},
            "how_to": {"de": f"3 Tipps für {p.category or 'deinen Alltag'}", "en": f"3 tips for {p.category or 'everyday life'}"},
            "unboxing": {"de": f"Ehrliches Unboxing: {name}", "en": f"Honest unboxing: {name}"},
        }
        lk = "de" if lang == "de" else "en"
        hook = hooks.get(angle, hooks["demo"])[lk]
        if lk == "de":
            scenes = [{"visual": "Alltagssituation mit dem Problem zeigen", "text_overlay": hook},
                      {"visual": "Produkt in Nahaufnahme", "text_overlay": name},
                      {"visual": "Produkt in Anwendung", "text_overlay": "So funktioniert's"},
                      {"visual": "Ergebnis zeigen", "text_overlay": f"Link in Bio – {brand_name}"}]
            caption = f"{name} im Einsatz. Alle Details & Lieferzeit im Shop. 👉 Link in Bio"
        else:
            scenes = [{"visual": "Show the everyday problem", "text_overlay": hook},
                      {"visual": "Product close-up", "text_overlay": name},
                      {"visual": "Product in use", "text_overlay": "How it works"},
                      {"visual": "Show the result", "text_overlay": f"Link in bio – {brand_name}"}]
            caption = f"{name} in action. Details & delivery time in the shop. 👉 Link in bio"
        out = {"hook": hook, "scenes": scenes, "caption": caption}
        hashtags = []
    # merge measured trend tags (sources tracked) and LLM/template tags
    base = [slugify(w).replace("-", "") for w in [p.category, p.keyword] if w]
    sources = {}
    merged = []
    for tag, src in [(t, "trend-daten") for t in trend_tags] + [(t, provider) for t in hashtags] + \
                    [(t, "produktdaten") for t in base]:
        tag = re.sub(r"[^a-z0-9äöüß_]", "", tag.lower())
        if tag and tag not in merged:
            merged.append(tag)
            sources[tag] = src
    out["hashtags"] = merged[: spec["tags"] + 2]
    out["hashtag_sources"] = {t: sources[t] for t in out["hashtags"]}
    out["generated_by"] = provider
    text = f"{out['hook']} {out['caption']} " + " ".join(s.get("text_overlay", "") for s in out["scenes"])
    out["compliance"] = check_marketing_text(text)
    return out


# --------------------------------------------------------------------- support
SUPPORT_SIGNATURE = {"de": "Dein Kundenservice", "en": "Customer Service", "fr": "Le service client",
                     "es": "Atención al cliente", "it": "Servizio clienti", "nl": "Klantenservice"}
LANGUAGE_NAMES = {"de": "German", "en": "English", "fr": "French", "es": "Spanish", "it": "Italian", "nl": "Dutch"}


def support_reply(session: Session, ticket, facts: dict, lang: str) -> tuple[str, str]:
    language = LANGUAGE_NAMES.get(lang, "the customer's language")
    res = generate(
        session,
        f"You are a polite customer service agent for a small online shop. Write only in {language}. "
        "Answer ONLY with the verified facts given. Never promise a delivery date, refund or compensation that is "
        "not in the facts. If the facts contain no order, do not claim you checked an order; ask for the order "
        "number instead. Never state product properties, suitability, materials or policies that are not in the "
        "facts; for such questions say a team member will check and reply. "
        "Never refer the customer to a supplier, manufacturer, carrier or any other third party: "
        "the shop handles all contact itself. If something is unclear, say a team member will check and reply. "
        "End with a short closing phrase but no name or signature; the signature is added automatically.",
        f"Customer message: {ticket.message[:2000]}\nVerified facts: {facts}\nWrite the reply e-mail body only.",
        max_tokens=600,
    )
    if res:
        return finish_support_reply(res.text, lang), res.provider
    return _support_template(ticket, facts, lang), "template"


def finish_support_reply(text: str, lang: str) -> str:
    """Drop any signature or placeholder the model added at the end and append the shop's own."""
    known = {s.lower() for s in SUPPORT_SIGNATURE.values()}
    lines = text.rstrip().splitlines()
    while lines:
        last = lines[-1].strip()
        if not last or last.lower().rstrip(".,!") in known or re.fullmatch(r"\[[^\]]*\]", last):
            lines.pop()
        else:
            break
    return "\n".join(lines) + "\n" + SUPPORT_SIGNATURE.get(lang, SUPPORT_SIGNATURE["en"])


def _support_template(ticket, facts: dict, lang: str) -> str:
    order = facts.get("order")
    de = lang == "de"
    name = ticket.customer_name or ("Kundin, lieber Kunde" if de else "customer")
    lines = [f"Hallo {name}," if de else f"Hello {name},", ""]
    lines.append("vielen Dank für deine Nachricht." if de else "thank you for your message.")
    if order:
        status_de = {"new": "eingegangen und wird vorbereitet", "forwarded": "an unser Versandlager übergeben",
                     "shipped": "versendet", "delivered": "laut Sendungsverfolgung zugestellt",
                     "refunded": "erstattet", "cancelled": "storniert", "returned": "als Rücksendung erfasst"}
        st = status_de.get(order["status"], order["status"]) if de else order["status"]
        lines.append(f"Deine Bestellung {order['number']} ist {st}." if de else f"Your order {order['number']} is {st}.")
        if order.get("tracking_number"):
            lines.append((f"Sendungsnummer: {order['tracking_number']} ({order.get('carrier') or 'Versanddienstleister'})."
                          if de else f"Tracking number: {order['tracking_number']}."))
        if order.get("delivery_days"):
            lines.append((f"Die Lieferzeit liegt laut Lieferant bei {order['delivery_days']} Werktagen ab Versand – "
                          "ein genaues Datum können wir leider nicht zusagen.") if de else
                         f"Supplier delivery estimate: {order['delivery_days']} business days; we cannot guarantee a date.")
    elif ticket.intent in ("order_status", "shipping"):
        lines.append("Bitte nenne uns deine Bestellnummer, damit wir nachsehen können." if de
                     else "Please send us your order number so we can check.")
    if ticket.intent in ("refund", "return"):
        lines.append("Dein Anliegen zur Rückgabe/Erstattung haben wir aufgenommen. Ein Teammitglied prüft es und meldet "
                     "sich mit den nächsten Schritten." if de else
                     "We have logged your return/refund request; a team member will follow up with next steps.")
    if ticket.intent == "complaint":
        lines.append("Es tut uns leid, dass etwas nicht gepasst hat. Wir kümmern uns persönlich darum." if de
                     else "We're sorry something went wrong. A team member will take care of it personally.")
    lines += ["", "Viele Grüße" if de else "Best regards", "Dein Kundenservice" if de else "Customer Service"]
    return "\n".join(lines)
