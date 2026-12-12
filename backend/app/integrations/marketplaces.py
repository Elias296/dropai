"""Market data from official marketplace APIs (keys required).

* eBay Browse API  – active listings: count (competition) and price spread.
* AliExpress Open Platform (affiliate product query) – needs an approved app.
* YouTube Data API v3 – recent video count/views for a keyword (social demand).

Amazon: the Product Advertising API needs an approved Associates account with
qualifying sales; it is not implemented. Scraping Amazon, TikTok or Instagram
is not permitted access and is deliberately not done.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import statistics
import time
from datetime import datetime, timedelta, timezone

from sqlmodel import Session

from ..security import get_secret
from .http import IntegrationError, client, require, ttl_cache

# ------------------------------------------------------------------ eBay
_ebay_token: dict = {}


def _ebay_access_token(client_id: str, client_secret: str) -> str:
    cached = _ebay_token.get(client_id)
    if cached and cached[1] > time.time() + 60:
        return cached[0]
    basic = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
    with client() as c:
        r = c.post("https://api.ebay.com/identity/v1/oauth2/token",
                   headers={"Authorization": f"Basic {basic}",
                            "Content-Type": "application/x-www-form-urlencoded"},
                   data={"grant_type": "client_credentials",
                         "scope": "https://api.ebay.com/oauth/api_scope"})
    if r.status_code != 200:
        raise IntegrationError(f"eBay OAuth fehlgeschlagen: HTTP {r.status_code} {r.text[:200]}")
    data = r.json()
    _ebay_token[client_id] = (data["access_token"], time.time() + int(data.get("expires_in", 7200)))
    return data["access_token"]


def ebay_search(session: Session, keyword: str, marketplace: str = "EBAY_DE", limit: int = 50) -> dict:
    cid, secret = get_secret(session, "ebay_client_id"), get_secret(session, "ebay_client_secret")
    require(ebay_client_id=cid, ebay_client_secret=secret)
    return _ebay_search_cached(cid, secret, keyword, marketplace, limit)


@ttl_cache(21600)
def _ebay_search_cached(cid: str, secret: str, keyword: str, marketplace: str, limit: int) -> dict:
    token = _ebay_access_token(cid, secret)
    with client(headers={"Authorization": f"Bearer {token}",
                         "X-EBAY-C-MARKETPLACE-ID": marketplace}) as c:
        r = c.get("https://api.ebay.com/buy/browse/v1/item_summary/search",
                  params={"q": keyword, "limit": limit, "filter": "conditions:{NEW}"})
    if r.status_code != 200:
        raise IntegrationError(f"eBay Browse API HTTP {r.status_code}: {r.text[:200]}")
    data = r.json()
    prices = []
    for it in data.get("itemSummaries", []) or []:
        p = it.get("price") or {}
        if p.get("currency") == "EUR":
            try:
                prices.append(float(p["value"]))
            except (KeyError, ValueError):
                pass
    return {
        "total_listings": data.get("total", 0),
        "sample_size": len(prices),
        "median_price": round(statistics.median(prices), 2) if prices else None,
        "p25": round(statistics.quantiles(prices, n=4)[0], 2) if len(prices) >= 4 else None,
        "p75": round(statistics.quantiles(prices, n=4)[2], 2) if len(prices) >= 4 else None,
        "marketplace": marketplace,
        "source": "eBay Browse API (aktive Angebote, keine Verkaufszahlen)",
    }


def ebay_test(session: Session) -> str:
    cid, secret = get_secret(session, "ebay_client_id"), get_secret(session, "ebay_client_secret")
    require(ebay_client_id=cid, ebay_client_secret=secret)
    _ebay_access_token(cid, secret)
    return "OAuth-Token erhalten – Verbindung OK"


# ------------------------------------------------------------------ AliExpress
def _ali_sign(params: dict, secret: str) -> str:
    payload = "".join(f"{k}{params[k]}" for k in sorted(params))
    return hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest().upper()


def aliexpress_search(session: Session, keyword: str, country: str = "DE", page_size: int = 20) -> list[dict]:
    key, secret = get_secret(session, "aliexpress_app_key"), get_secret(session, "aliexpress_app_secret")
    tracking_id = get_secret(session, "aliexpress_tracking_id")
    require(aliexpress_app_key=key, aliexpress_app_secret=secret)
    params = {
        "method": "aliexpress.affiliate.product.query",
        "app_key": key,
        "sign_method": "sha256",
        "timestamp": str(int(time.time() * 1000)),
        "keywords": keyword,
        "target_currency": "EUR",
        "target_language": "DE",
        "ship_to_country": country,
        "page_size": str(page_size),
    }
    if tracking_id:
        params["tracking_id"] = tracking_id
    params["sign"] = _ali_sign(params, secret)
    with client() as c:
        r = c.post("https://api-sg.aliexpress.com/sync", data=params)
    body = r.json() if r.status_code == 200 else {}
    resp = body.get("aliexpress_affiliate_product_query_response", {}).get("resp_result", {})
    if not resp or str(resp.get("resp_code")) != "200":
        raise IntegrationError(f"AliExpress API: {body.get('error_response', resp) or r.text[:200]}")
    products = (resp.get("result") or {}).get("products", {}).get("product", []) or []
    out = []
    for p in products:
        out.append({
            "id": str(p.get("product_id")),
            "title": p.get("product_title", ""),
            "price_eur": float(p.get("target_sale_price") or 0) or None,
            "image": p.get("product_main_image_url", ""),
            "url": p.get("product_detail_url", ""),
            "rating_pct": p.get("evaluate_rate"),
            "volume_30d": p.get("lastest_volume"),  # reported by AliExpress itself
            "category": p.get("second_level_category_name") or p.get("first_level_category_name", ""),
        })
    return out


# ------------------------------------------------------------------ YouTube
def youtube_stats(session: Session, keyword: str, region: str = "DE", days: int = 30) -> dict:
    key = get_secret(session, "youtube_api_key")
    require(youtube_api_key=key)
    return _youtube_cached(key, keyword, region, days)


@ttl_cache(43200)
def _youtube_cached(key: str, keyword: str, region: str, days: int) -> dict:
    after = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    with client() as c:
        r = c.get("https://www.googleapis.com/youtube/v3/search", params={
            "part": "snippet", "q": keyword, "type": "video", "maxResults": 25,
            "publishedAfter": after, "regionCode": region, "order": "viewCount", "key": key})
        if r.status_code != 200:
            raise IntegrationError(f"YouTube API HTTP {r.status_code}: {r.text[:200]}")
        data = r.json()
        ids = [it["id"]["videoId"] for it in data.get("items", []) if it.get("id", {}).get("videoId")]
        views, tags, top = [], {}, []
        if ids:
            r2 = c.get("https://www.googleapis.com/youtube/v3/videos",
                       params={"part": "statistics,snippet", "id": ",".join(ids), "key": key})
            for v in r2.json().get("items", []):
                vc = int(v.get("statistics", {}).get("viewCount", 0))
                views.append(vc)
                for t in v.get("snippet", {}).get("tags", [])[:15]:
                    tags[t.lower()] = tags.get(t.lower(), 0) + 1
                top.append({"title": v["snippet"]["title"], "views": vc,
                            "url": f"https://www.youtube.com/watch?v={v['id']}"})
    top.sort(key=lambda x: -x["views"])
    return {
        "total_results_estimate": data.get("pageInfo", {}).get("totalResults"),
        "videos_sampled": len(views),
        "median_views": int(statistics.median(views)) if views else None,
        "top_videos": top[:5],
        "top_tags": sorted(tags, key=lambda t: -tags[t])[:20],
        "window_days": days,
        "source": "YouTube Data API v3",
    }


def youtube_test(session: Session) -> str:
    youtube_stats(session, "test", days=7)
    return "API-Key gültig"
