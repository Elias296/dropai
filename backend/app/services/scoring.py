"""Transparent product score (0–100) from measured data only.

Each of the 11 criteria returns a score *or None* ("keine Daten"). The total is
the weighted mean of the criteria that have data, and ``coverage`` says how
much of the total weight was actually backed by data. Nothing is estimated
from thin air: no invented sales numbers, no profit forecasts.
"""
from __future__ import annotations

import math

from .finance import suggested_price, unit_economics

WEIGHTS = {
    "demand": 15, "competition": 10, "purchase_price": 5, "sale_price": 5, "margin": 20,
    "shipping_time": 10, "target_audience": 5, "return_risk": 8, "quality": 10,
    "ad_potential": 7, "growth": 5,
}
LABELS = {
    "demand": "Aktuelle Nachfrage", "competition": "Konkurrenz", "purchase_price": "Einkaufspreis",
    "sale_price": "Möglicher Verkaufspreis", "margin": "Gewinnmarge", "shipping_time": "Versanddauer",
    "target_audience": "Zielgruppe", "return_risk": "Retourenrisiko", "quality": "Produktqualität",
    "ad_potential": "Werbepotenzial", "growth": "Langfristiges Wachstum",
}

PROFILES = {
    "pet": (["dog", "hund", "cat", "katze", "pet", "haustier", "leash", "leine", "napf", "kratzbaum"],
            "Haustierbesitzer:innen (25–55)", 75, 75),
    "home": (["kitchen", "küche", "organizer", "storage", "aufbewahrung", "household", "haushalt",
              "cleaning", "reinigung", "bathroom", "bad", "shelf", "regal"], "Haushalte (25–60)", 75, 65),
    "fitness": (["fitness", "yoga", "workout", "resistance band", "widerstandsband", "gym", "sport",
                 "massage", "posture", "haltung"], "Sportinteressierte (18–45)", 65, 70),
    "beauty": (["beauty", "makeup", "hair", "haar", "nail", "nagel", "skin", "haut", "face", "gesicht"],
               "Beauty-Interessierte (16–40)", 60, 75),
    "tech": (["phone", "handy", "smartphone", "usb", "charger", "ladegerät", "bluetooth", "led", "gadget",
              "cable", "kabel", "projector", "projektor"], "Technikaffine Käufer:innen (16–45)", 55, 70),
    "fashion": (["shirt", "dress", "kleid", "hoodie", "jacket", "jacke", "shoes", "schuhe", "sneaker",
                 "leggings", "pants", "hose"], "Mode-Käufer:innen (16–35)", 30, 60),
    "car": (["car", "auto", "kfz", "vehicle", "fahrzeug"], "Autofahrer:innen (20–60)", 70, 65),
    "kids": (["baby", "kids", "kinder", "toy", "spielzeug"], "Eltern (25–40)", 65, 70),
    "outdoor": (["camping", "outdoor", "hiking", "wandern", "garden", "garten", "bike", "fahrrad"],
                "Outdoor- und Gartenfans (25–60)", 70, 60),
    "office": (["desk", "schreibtisch", "office", "büro", "laptop", "monitor"],
               "Homeoffice-Nutzer:innen (22–50)", 75, 55),
}
VISUAL_WORDS = ["gadget", "led", "light", "licht", "cleaning", "reinigung", "organizer", "magnetic", "magnet",
                "portable", "mini", "projector", "projektor", "massage", "posture", "before", "transform",
                "foldable", "faltbar", "pet", "hund", "katze", "kitchen", "küche", "car", "auto"]
FRAGILE = ["glass", "glas", "ceramic", "keramik", "porcelain", "porzellan", "mirror", "spiegel"]


def _clamp(x: float, lo: float = 0, hi: float = 100) -> float:
    return max(lo, min(hi, x))


def _log_score(value: float, slope: float, offset: float) -> float:
    return _clamp(slope * math.log10(max(value, 1)) + offset)


def _profile(text: str):
    t = text.lower()
    best, hits = None, 0
    for key, (words, audience, ret, ad) in PROFILES.items():
        n = sum(1 for w in words if w in t)
        if n > hits:
            best, hits = (key, audience, ret, ad), n
    return best


def _crit(key, score, confidence, source, value, rationale):
    return {"key": key, "label": LABELS[key], "weight": WEIGHTS[key],
            "score": None if score is None else round(score), "confidence": confidence,
            "source": source, "value": value, "rationale": rationale}


def score_product(p, cfg: dict) -> dict:
    s = p.signals or {}
    text = f"{p.title} {p.category} {p.keyword}"
    prof = _profile(text)
    out = []

    # 1 demand ------------------------------------------------------------
    parts, srcs, vals = [], [], []
    wiki = s.get("wikipedia")
    if wiki and wiki.get("avg_last3") is not None:
        parts.append(_log_score(wiki["avg_last3"], 20, -20))
        srcs.append("Wikipedia")
        vals.append(f"Ø {int(wiki['avg_last3'])} Aufrufe/Monat ({wiki['article']})")
    yt = s.get("youtube")
    if yt and yt.get("median_views"):
        parts.append(_log_score(yt["median_views"], 20, -30))
        srcs.append("YouTube")
        vals.append(f"Median {yt['median_views']} Views (30 T.)")
    ali = s.get("aliexpress")
    if ali and ali.get("volume_30d"):
        parts.append(_log_score(float(ali["volume_30d"]), 20, 10))
        srcs.append("AliExpress")
        vals.append(f"{ali['volume_30d']} Verkäufe/30 T. laut AliExpress")
    gt = s.get("google_trends_match")
    if parts:
        score = sum(parts) / len(parts) + (10 if gt else 0)
        out.append(_crit("demand", _clamp(score), "medium" if len(parts) > 1 else "low", " + ".join(srcs),
                         "; ".join(vals), "Logarithmisch skaliert aus gemessenem Interesse. "
                         + ("Begriff ist aktuell in Google Trends. " if gt else "")
                         + "Interesse ≠ Kaufabsicht."))
    else:
        out.append(_crit("demand", None, "none", "–", "keine Daten",
                         "Keine Nachfragedaten (Wikipedia-Artikel fehlt, YouTube/AliExpress nicht verbunden)."))

    # 2 competition -------------------------------------------------------
    eb = s.get("ebay")
    if eb and eb.get("total_listings") is not None:
        n = eb["total_listings"]
        out.append(_crit("competition", _clamp(100 - 20 * math.log10(max(n, 1))), "medium", "eBay Browse API",
                         f"{n} aktive Angebote ({eb.get('marketplace')})",
                         "Mehr aktive Angebote = mehr Wettbewerb. Misst Angebotsdichte, nicht Verkäufe."))
    elif yt and yt.get("total_results_estimate"):
        n = yt["total_results_estimate"]
        out.append(_crit("competition", _clamp(110 - 15 * math.log10(max(n, 1))), "low", "YouTube",
                         f"~{n} Videos in 30 Tagen", "Content-Dichte als grober Wettbewerbs-Indikator."))
    else:
        out.append(_crit("competition", None, "none", "–", "keine Daten", "eBay/YouTube nicht verbunden."))

    # 3 purchase price ----------------------------------------------------
    if p.purchase_price is not None:
        pp = p.purchase_price
        sc = 70 if pp < 5 else 90 if pp <= 25 else 70 if pp <= 60 else 45
        out.append(_crit("purchase_price", sc, "high" if p.source in ("cj", "aliexpress") else "medium",
                         p.source, f"{pp:.2f} €",
                         "5–25 € Einkauf: geringes Kapitalrisiko bei ausreichend absolutem Gewinn pro Stück."))
    else:
        out.append(_crit("purchase_price", None, "none", "–", "keine Daten", "Kein Einkaufspreis erfasst."))

    # 4 + 5 sale price & margin -------------------------------------------
    shipping = p.shipping_cost if p.shipping_cost is not None else None
    sale, sale_src, sale_conf = None, "", "low"
    if p.market_price:
        sale, sale_src, sale_conf = p.market_price, p.market_price_source or "Marktpreis", "medium"
        if p.target_price:
            sale = min(p.target_price, p.market_price)
    elif p.target_price:
        sale, sale_src = p.target_price, "dein Zielpreis"
    elif p.purchase_price is not None and shipping is not None:
        sale, sale_src = suggested_price(p.purchase_price, shipping, cfg), \
            f"Kalkulationsfaktor ×{cfg['pricing']['markup_factor']} (keine Marktdaten)"
    if sale:
        sc = 35 if sale < 10 else 65 if sale < 19 else 85 if sale <= 59 else 60 if sale <= 120 else 40
        out.append(_crit("sale_price", sc, sale_conf, sale_src, f"{sale:.2f} € brutto",
                         "Impulskauf-Bereich 19–59 € konvertiert in organischem Social-Traffic am leichtesten."))
    else:
        out.append(_crit("sale_price", None, "none", "–", "keine Daten", "Weder Marktpreis noch Zielpreis."))

    if sale and p.purchase_price is not None and shipping is not None:
        ue = unit_economics(sale, p.purchase_price, shipping, cfg)
        m = ue["margin_pct"]
        conf = "medium" if p.market_price else "low"
        rationale = (f"Nach USt., Zahlungsgebühren, erwarteten Retourenkosten: {ue['profit']:.2f} € Gewinn/Stück "
                     f"(ohne Werbekosten max. {ue['max_ad_cost_breakeven']:.2f} € CPA bis Break-even).")
        if not p.market_price:
            rationale += " Achtung: Preis stammt aus deinem Kalkulationsfaktor, nicht vom Markt."
        out.append(_crit("margin", _clamp(m * 2.2), conf, "Berechnung", f"{m:.1f} % netto", rationale))
    else:
        out.append(_crit("margin", None, "none", "–", "keine Daten",
                         "Einkaufspreis, Versandkosten oder Verkaufspreis fehlt."))

    # 6 shipping time ------------------------------------------------------
    if p.shipping_days_max:
        d = p.shipping_days_max
        sc = 95 if d <= 7 else 75 if d <= 12 else 45 if d <= 20 else 20
        out.append(_crit("shipping_time", sc, "medium", p.source,
                         f"{p.shipping_days_min or '?'}–{d} Tage",
                         "Lange Lieferzeiten erhöhen Stornos, Support-Anfragen und Chargebacks."))
    else:
        out.append(_crit("shipping_time", None, "none", "–", "keine Daten", "Keine Lieferzeit vom Lieferanten."))

    # 7 target audience ----------------------------------------------------
    if prof:
        out.append(_crit("target_audience", 70, "low", "Kategorie-Heuristik", prof[1],
                         "Klar definierbare Zielgruppe erleichtert organisches Targeting über Hashtags/Nischen."))
    else:
        out.append(_crit("target_audience", None, "none", "–", "unklar",
                         "Keine eindeutige Zielgruppe aus Titel/Kategorie ableitbar."))

    # 8 return risk ----------------------------------------------------------
    if prof:
        sc = prof[2] - (20 if any(f in text.lower() for f in FRAGILE) else 0)
        out.append(_crit("return_risk", _clamp(sc), "low", "Kategorie-Heuristik", f"Kategorie {prof[0]}",
                         "Höherer Wert = geringeres Risiko. Größen (Mode) und Bruchgefahr erhöhen Retouren."))
    else:
        out.append(_crit("return_risk", None, "none", "–", "keine Daten", "Kategorie nicht erkannt."))

    # 9 quality ---------------------------------------------------------------
    if p.sample_tested:
        out.append(_crit("quality", 90, "high", "eigener Mustertest", "Muster geprüft",
                         "Du hast ein physisches Muster geprüft – die verlässlichste Qualitätsquelle."))
    elif p.supplier_rating:
        out.append(_crit("quality", _clamp(p.supplier_rating * 20), "medium", "Lieferantenbewertung",
                         f"{p.supplier_rating:.1f}/5", "Plattform-Bewertung des Lieferanten."))
    elif ali and ali.get("rating_pct"):
        val = float(str(ali["rating_pct"]).rstrip("%"))
        out.append(_crit("quality", _clamp(val), "medium", "AliExpress", f"{val:.0f} % positiv",
                         "Positive Bewertungsquote laut AliExpress."))
    else:
        out.append(_crit("quality", None, "none", "–", "keine Daten",
                         "Keine Bewertung verfügbar – Muster bestellen und als geprüft markieren."))

    # 10 ad potential ------------------------------------------------------------
    visual = sum(1 for w in VISUAL_WORDS if w in text.lower())
    base = 70 if visual else 45
    src = "Keyword-Heuristik"
    if yt and yt.get("median_views"):
        base = (base + _log_score(yt["median_views"], 20, -20)) / 2
        src += " + YouTube"
    out.append(_crit("ad_potential", base, "low" if "YouTube" not in src else "medium", src,
                     "demonstrierbar" if visual else "schwer zu zeigen",
                     "Produkte mit sichtbarem Effekt (vorher/nachher, Licht, Ordnung) funktionieren in Kurzvideos."))

    # 11 growth -----------------------------------------------------------------
    if wiki and wiki.get("trend_pct") is not None:
        t = wiki["trend_pct"]
        yoy = wiki.get("yoy_pct")
        sc = 50 + _clamp(t / 2, -40, 45)
        val = f"{t:+.0f} % (letzte 3 Monate vs. davor)" + (f", {yoy:+.0f} % ggü. Vorjahr" if yoy is not None else "")
        out.append(_crit("growth", sc, "low", "Wikipedia", val,
                         "Verlauf des Informationsinteresses; saisonale Effekte möglich."))
    else:
        out.append(_crit("growth", None, "none", "–", "keine Daten", "Keine Zeitreihe verfügbar."))

    known = [c for c in out if c["score"] is not None]
    wsum = sum(c["weight"] for c in known)
    total = round(sum(c["score"] * c["weight"] for c in known) / wsum, 1) if wsum else None
    coverage = round(wsum / sum(WEIGHTS.values()) * 100)
    return {"score": total, "coverage": coverage, "breakdown": out, "summary": _summary(out, total, coverage)}


def _summary(out: list[dict], total, coverage) -> str:
    if total is None:
        return "Noch keine bewertbaren Daten. Lieferant verbinden oder Preise manuell erfassen."
    known = [c for c in out if c["score"] is not None]
    strong = [c["label"] for c in sorted(known, key=lambda c: -c["score"])[:2] if c["score"] >= 70]
    weak = [c["label"] for c in sorted(known, key=lambda c: c["score"])[:2] if c["score"] < 50]
    missing = [c["label"] for c in out if c["score"] is None]
    txt = f"Score {total:.0f}/100 auf Basis von {coverage} % der Kriterien-Gewichtung."
    if strong:
        txt += f" Stärken: {', '.join(strong)}."
    if weak:
        txt += f" Schwächen: {', '.join(weak)}."
    if missing:
        txt += f" Ohne Daten: {', '.join(missing)}."
    if coverage < 50:
        txt += " Vorläufig – zu wenig Datenbasis für eine Entscheidung."
    return txt
