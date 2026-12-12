"""Rule-based product and advertising compliance checks (DE/EU focus).

This is a risk filter, not legal advice. "block" means DropAI will not list or
advertise the product; "warn" means extra obligations exist that you must
fulfil (and confirm) before selling.
"""
from __future__ import annotations

import re

BLOCK_RULES: list[tuple[str, list[str], str]] = [
    ("weapons", ["weapon", "waffe", "gun", "pistol", "pistole", "airsoft", "softair", "crossbow", "armbrust",
                 "taser", "elektroschocker", "stun gun", "schlagring", "brass knuckle", "butterfly knife",
                 "balisong", "springmesser", "switchblade", "throwing star", "wurfstern", "tactical knife",
                 "pepper spray", "pfefferspray", "teleskopschlagstock", "baton"],
     "Waffen und waffenähnliche Gegenstände (WaffG) – ausgeschlossen."),
    ("drugs_tobacco", ["cbd", "thc", "cannabis", "kratom", "vape", "e-cig", "e-zigarette", "e-liquid",
                       "nicotine", "nikotin", "tobacco", "tabak", "shisha tobacco", "snus", "poppers",
                       "grinder for weed", "bong"],
     "Betäubungsmittel, Tabak-/Nikotin- und verwandte Produkte – ausgeschlossen."),
    ("medical", ["medical device", "medizinprodukt", "covid test", "schnelltest", "pregnancy test",
                 "hearing aid", "hörgerät", "contact lens", "kontaktlinse", "prescription", "rezeptpflichtig",
                 "antibiotic", "syringe", "spritze", "insulin", "blood pressure monitor", "blutdruckmessgerät",
                 "thermometer clinical", "pulse oximeter", "pulsoximeter"],
     "Medizinprodukte (MDR) und Arzneimittel – Zulassung erforderlich, ausgeschlossen."),
    ("supplements", ["supplement", "nahrungsergänzung", "diet pill", "abnehmpille", "fat burner",
                     "fatburner", "weight loss pill", "steroid", "sarms", "testosterone booster"],
     "Nahrungsergänzungsmittel/Diätmittel – Lebensmittelrecht und Health-Claims-VO, ausgeschlossen."),
    ("surveillance", ["spy camera", "spionagekamera", "hidden camera", "versteckte kamera", "spy pen",
                      "gps tracker hidden", "abhörgerät", "bug detector listening", "voice recorder hidden"],
     "Versteckte Kameras/Abhörgeräte sind in DE verbotene Sendeanlagen (§ 8 TDDDG) – ausgeschlossen."),
    ("illegal_traffic", ["radar detector", "radarwarner", "blitzerwarner", "jammer", "störsender",
                         "license plate cover", "kennzeichen abdeckung"],
     "In DE verbotene Verkehrs-/Funktechnik – ausgeschlossen."),
    ("lasers", ["laser pointer high power", "laserpointer stark", "burning laser", "class 3b", "class 4 laser",
                "klasse 3b", "klasse 4"],
     "Starke Laserpointer – gefährlich und vielfach verboten, ausgeschlossen."),
    ("counterfeit", ["replica", "replik", "fake", "dupe", "1:1 copy", "kopie von", "inspired by",
                     "first copy", "aaa quality"],
     "Hinweis auf Fälschungen/Nachahmungen – ausgeschlossen (MarkenG, Produktpiraterie)."),
    ("adult_hazard", ["adult toy", "sex toy", "explosive", "firework", "feuerwerk", "pyro", "lighter fluid",
                      "butane refill", "gas canister", "aerosol paint", "live animal", "lebendes tier",
                      "seeds cannabis", "hanfsamen", "mercury", "quecksilber"],
     "Gefahrgut, Pyrotechnik, Tiere oder Erotikartikel – im Basis-Setup ausgeschlossen."),
]

WARN_RULES: list[tuple[str, list[str], str]] = [
    ("electronics", ["usb", "led", "charger", "ladegerät", "bluetooth", "wireless", "electric", "elektrisch",
                     "akku", "power bank", "powerbank", "lamp", "lampe", "speaker", "lautsprecher", "heater",
                     "massager", "massagegerät", "humidifier", "luftbefeuchter", "projector", "projektor"],
     "Elektrogerät: CE-Kennzeichnung, ElektroG/WEEE-Registrierung (stiftung ear) vor Verkauf in DE nötig."),
    ("batteries", ["battery", "batterie", "akku", "lithium", "power bank", "powerbank", "rechargeable"],
     "Batterien: Registrierung nach BattDG und Versandbeschränkungen (Lithium = Gefahrgut beim Transport)."),
    ("toys_kids", ["toy", "spielzeug", "kids", "kinder", "baby", "children", "infant", "teether", "beißring"],
     "Kinderprodukte/Spielzeug: CE, EN 71, strenge Produktsicherheit – Konformitätsnachweise anfordern."),
    ("cosmetics", ["cream", "creme", "serum", "lotion", "cosmetic", "kosmetik", "skincare", "hautpflege",
                   "lipstick", "nail polish", "nagellack", "shampoo", "perfume", "parfüm", "teeth whitening",
                   "zahnaufhellung"],
     "Kosmetik: EU-Kosmetikverordnung (CPNP-Notifizierung, Sicherheitsbewertung, verantwortliche Person)."),
    ("food_contact", ["bottle", "flasche", "cup", "becher", "mug", "tasse", "lunch box", "brotdose", "kitchen",
                      "küche", "baking", "backform", "cutting board", "schneidebrett", "straw", "strohhalm"],
     "Lebensmittelkontakt: Konformitätserklärung (VO (EG) 1935/2004) beim Lieferanten anfordern."),
    ("textiles", ["shirt", "t-shirt", "hoodie", "dress", "kleid", "pants", "hose", "socks", "socken",
                  "leggings", "jacket", "jacke", "scarf", "schal"],
     "Textilien: Textilkennzeichnung (Faserzusammensetzung) Pflicht; Größen → höheres Retourenrisiko."),
    ("drones_radio", ["drone", "drohne", "walkie", "radio transmitter", "funkgerät", "rc car", "ferngesteuert"],
     "Funkanlagen: RED-Konformität (CE); Drohnen zusätzlich EU-Drohnenverordnung."),
    ("magnets_small_parts", ["magnet", "magnetic balls", "magnetkugeln", "button cell", "knopfzelle"],
     "Kleine starke Magnete/Knopfzellen: Verschluckungsgefahr – Warnhinweise und Altersgrenzen beachten."),
]

# Well-known brands -> listing would infringe trademark unless you are an authorised reseller.
BRANDS = ["apple", "iphone", "airpods", "samsung", "galaxy", "sony", "playstation", "nintendo", "xbox",
          "nike", "adidas", "puma", "under armour", "gucci", "louis vuitton", "chanel", "prada", "hermes",
          "rolex", "omega", "cartier", "ray-ban", "disney", "marvel", "pokemon", "pokémon", "lego", "barbie",
          "hello kitty", "star wars", "harry potter", "dyson", "stanley", "yeti", "owala", "north face",
          "supreme", "moncler", "dior", "versace", "balenciaga", "tesla", "gopro", "bose", "jbl", "beats",
          "philips", "bosch", "nespresso", "thermomix", "stabilo", "crocs", "birkenstock", "lululemon"]

GPSR_NOTE = ("GPSR (EU 2023/988): Für Produkte von Herstellern außerhalb der EU brauchst du eine "
             "verantwortliche Person in der EU sowie Hersteller-/Kontakt- und Sicherheitsangaben im Angebot.")

MISLEADING_PATTERNS: list[tuple[str, str]] = [
    (r"\b(heilt|heilen|cures?|healing|therapeut\w*|medizinisch|clinically|klinisch)\b",
     "Heil-/Gesundheitsversprechen (HWG/UWG) – nicht zulässig."),
    (r"\b(garantiert|guaranteed|100\s?%|risikofrei|risk[- ]free)\b",
     "Absolutes Versprechen/Garantie – nur mit echter, belegbarer Garantie zulässig."),
    (r"\b(beste[rsn]?|best|no\.?\s?1|nr\.?\s?1|number one|weltweit führend)\b",
     "Unbelegte Superlative (Alleinstellungswerbung) – irreführend, wenn nicht belegt."),
    (r"\b(nur heute|only today|letzte chance|last chance|nur noch \d+|only \d+ left)\b",
     "Künstliche Verknappung/Zeitdruck – irreführend, wenn nicht real."),
    (r"\b(tausende|thousands of|millionen kunden|bestseller|viral|ausverkauft|sold out)\b",
     "Unbelegte Popularitäts-/Verkaufsbehauptung."),
    (r"\b(\d+[.,]?\d*\s?(sterne|stars)|bewertet mit|rated)\b",
     "Bewertungsangabe – nur mit echten, verifizierten Bewertungen zulässig."),
    (r"\b(öko\w*|eco[- ]?friendly|umweltfreundlich\w*|umweltschonend\w*|nachhaltig\w*|sustainab\w*|"
     r"klimaneutral\w*|klimafreundlich\w*|carbon[- ]neutral|environmentally[- ]friendly|"
     r"(?<!in )(?<!in der )bio\b|organic\b)",
     "Umweltaussage – nach EU Green-Claims-Regeln nur mit Nachweis zulässig."),
    (r"\b(gratis versand|free shipping|kostenloser versand)\b",
     "Versandversprechen – nur wenn tatsächlich so angeboten."),
    (r"\b(lieferung in \d+|delivered in \d+|morgen da|next[- ]day)\b",
     "Lieferzeitversprechen – nur mit belastbarer Lieferzeit des Lieferanten."),
]


def _words(text: str) -> str:
    return " " + re.sub(r"\s+", " ", (text or "").lower()) + " "


def _hits(text: str, words: list[str]) -> list[str]:
    t = _words(text)
    return [w for w in words if re.search(rf"(?<![a-zäöüß]){re.escape(w)}(?![a-zäöüß])", t)]


def check_product(title: str, description: str = "", category: str = "", ships_from_outside_eu: bool = True) -> dict:
    text = f"{title} {category} {description}"
    blocks, warnings = [], []
    for key, words, msg in BLOCK_RULES:
        hits = _hits(text, words)
        if hits:
            blocks.append({"rule": key, "matched": hits, "message": msg})
    brand_hits = _hits(text, BRANDS)
    if brand_hits:
        blocks.append({"rule": "trademark", "matched": brand_hits,
                       "message": "Geschützte Marke im Titel/Text – Verkauf nur als autorisierter Händler. "
                                  "Markenrecherche: DPMAregister / EUIPO eSearch."})
    for key, words, msg in WARN_RULES:
        hits = _hits(text, words)
        if hits:
            warnings.append({"rule": key, "matched": hits, "message": msg})
    if ships_from_outside_eu:
        warnings.append({"rule": "gpsr", "matched": [], "message": GPSR_NOTE})
    return {
        "status": "blocked" if blocks else ("warning" if warnings else "ok"),
        "blocks": blocks,
        "warnings": warnings,
        "disclaimer": "Automatische Risikoprüfung, keine Rechtsberatung.",
    }


def check_marketing_text(text: str) -> dict:
    findings = []
    lowered = (text or "").lower()
    for pattern, msg in MISLEADING_PATTERNS:
        for m in re.finditer(pattern, lowered):
            findings.append({"match": m.group(0), "message": msg})
    return {"status": "review" if findings else "ok", "findings": findings}
