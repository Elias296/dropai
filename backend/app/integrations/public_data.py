"""Free, key-less, officially offered data sources (tested live from this machine).

* Google Trends "Trending now" RSS feed  (trends.google.com/trending/rss)
* Wikimedia REST API – article page views (interest signal over time)
* ECB euro foreign exchange reference rates
* RDAP – domain registration lookup (for brand-name checks)
"""
from __future__ import annotations

import re
import statistics
from datetime import date

from defusedxml import ElementTree as ET

from .http import IntegrationError, client, ttl_cache

# ---------------------------------------------------------------- Google Trends
TRENDS_RSS = "https://trends.google.com/trending/rss?geo={geo}"
HT = "{https://trends.google.com/trending/rss}"


@ttl_cache(1800)
def google_daily_trends(geo: str = "DE") -> list[dict]:
    with client() as c:
        r = c.get(TRENDS_RSS.format(geo=geo))
    if r.status_code != 200:
        raise IntegrationError(f"Google Trends RSS antwortete mit HTTP {r.status_code}")
    root = ET.fromstring(r.content)
    items = []
    for item in root.iter("item"):
        news = [
            {
                "title": (n.findtext(f"{HT}news_item_title") or "").strip(),
                "url": n.findtext(f"{HT}news_item_url") or "",
                "source": n.findtext(f"{HT}news_item_source") or "",
            }
            for n in item.findall(f"{HT}news_item")
        ]
        items.append({
            "keyword": (item.findtext("title") or "").strip(),
            "traffic": item.findtext(f"{HT}approx_traffic") or "",
            "published": item.findtext("pubDate") or "",
            "picture": item.findtext(f"{HT}picture") or "",
            "news": news[:3],
            "url": f"https://trends.google.com/trends/explore?geo={geo}&q={(item.findtext('title') or '').strip()}",
        })
    return items


# ---------------------------------------------------------------- Wikipedia
WIKI_API = "https://{lang}.wikipedia.org/w/api.php"
PAGEVIEWS = ("https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/"
             "{lang}.wikipedia/all-access/user/{article}/monthly/{start}/{end}")


@ttl_cache(86400)
def wikipedia_article(keyword: str, lang: str = "de") -> str | None:
    with client() as c:
        r = c.get(WIKI_API.format(lang=lang),
                  params={"action": "opensearch", "search": keyword, "limit": 5, "format": "json"})
    if r.status_code != 200:
        raise IntegrationError(f"Wikipedia-Suche HTTP {r.status_code}")
    data = r.json()
    titles = data[1] if len(data) > 1 else []
    # opensearch is fuzzy ("fellbürste" -> "Stefan Felber"); a wrong article would be a false
    # demand signal, so only accept titles that really share a word with the keyword.
    return next((t for t in titles if _relevant(keyword, t)), None)


def _relevant(keyword: str, title: str) -> bool:
    kw_words = re.findall(r"[a-zäöüß0-9]{4,}", keyword.lower())
    title_l = title.lower()
    title_words = re.findall(r"[a-zäöüß0-9]{4,}", title_l)
    return any(w in title_l for w in kw_words) or any(w in keyword.lower() for w in title_words)


@ttl_cache(43200)
def wikipedia_interest(keyword: str, lang: str = "de", months: int = 15) -> dict | None:
    """Monthly page views for the article that best matches ``keyword``.

    Returns None when no matching article exists (= no data, not zero demand).
    """
    article = wikipedia_article(keyword, lang)
    if not article:
        return None
    today = date.today()
    end = date(today.year, today.month, 1)
    y, m = end.year, end.month - months
    while m <= 0:
        m += 12
        y -= 1
    start = date(y, m, 1)
    url = PAGEVIEWS.format(lang=lang, article=article.replace(" ", "_"),
                           start=start.strftime("%Y%m%d"), end=end.strftime("%Y%m%d"))
    with client() as c:
        r = c.get(url)
    if r.status_code == 404:
        return None
    if r.status_code != 200:
        raise IntegrationError(f"Wikimedia Pageviews HTTP {r.status_code}")
    rows = [{"month": it["timestamp"][:6], "views": it["views"]} for it in r.json().get("items", [])]
    # The current month is incomplete -> drop it.
    rows = [row for row in rows if row["month"] != today.strftime("%Y%m")]
    if len(rows) < 4:
        return None
    views = [row["views"] for row in rows]
    last3 = statistics.mean(views[-3:])
    prev = statistics.mean(views[:-3]) if len(views) > 3 else last3
    yoy = None
    if len(views) >= 15:
        base = statistics.mean(views[-15:-12])
        yoy = round((last3 - base) / base * 100, 1) if base else None
    return {
        "article": article,
        "lang": lang,
        "monthly": rows,
        "avg_last3": round(last3, 1),
        "avg_prev": round(prev, 1),
        "trend_pct": round((last3 - prev) / prev * 100, 1) if prev else None,
        "yoy_pct": yoy,
        "source": "Wikimedia Pageviews API",
        "source_url": f"https://{lang}.wikipedia.org/wiki/{article.replace(' ', '_')}",
    }


# ---------------------------------------------------------------- ECB rates
ECB_URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
FALLBACK_RATES = {"USD": 1.08, "GBP": 0.84, "CNY": 7.8, "CHF": 0.94, "PLN": 4.3}


@ttl_cache(21600)
def ecb_rates() -> dict:
    """Units of currency per 1 EUR, e.g. {'USD': 1.0855}."""
    try:
        with client() as c:
            r = c.get(ECB_URL)
        r.raise_for_status()
        root = ET.fromstring(r.content)
        rates, day = {}, ""
        for cube in root.iter():
            if cube.get("time"):
                day = cube.get("time")
            if cube.get("currency") and cube.get("rate"):
                rates[cube.get("currency")] = float(cube.get("rate"))
        return {"rates": rates, "date": day, "source": "EZB-Referenzkurse", "fallback": False}
    except Exception as exc:  # offline: use clearly labelled fallback
        return {"rates": FALLBACK_RATES, "date": "", "source": f"Fallback (EZB nicht erreichbar: {exc})",
                "fallback": True}


def to_eur(amount: float | None, currency: str) -> float | None:
    if amount is None:
        return None
    currency = (currency or "EUR").upper()
    if currency == "EUR":
        return round(amount, 2)
    rate = ecb_rates()["rates"].get(currency)
    if not rate:
        raise IntegrationError(f"Kein Wechselkurs für {currency}")
    return round(amount / rate, 2)


# ---------------------------------------------------------------- RDAP
@ttl_cache(3600)
def domain_status(domain: str) -> dict:
    """registered=True/False, or None if the registry offers no RDAP answer."""
    try:
        with client(timeout=10) as c:
            r = c.get(f"https://rdap.org/domain/{domain}")
        if r.status_code == 200:
            return {"domain": domain, "registered": True}
        if r.status_code == 404:
            return {"domain": domain, "registered": False}
        return {"domain": domain, "registered": None, "note": f"RDAP HTTP {r.status_code}"}
    except Exception as exc:
        return {"domain": domain, "registered": None, "note": str(exc)}
