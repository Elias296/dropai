"""CJdropshipping API v2 (official). Free account + API key from
https://cjdropshipping.com → Authorization → API.

Docs: https://developers.cjdropshipping.com/en/api/api2/
Rate limit for free accounts: ~1 request/second, auth: 1 call/second.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from datetime import datetime

from sqlmodel import Session

from ..security import get_secret, set_secret
from .http import IntegrationError, client, require

BASE = "https://developers.cjdropshipping.com/api2.0/v1"
_lock = threading.Lock()
_last_call = 0.0


def _throttle() -> None:
    global _last_call
    with _lock:
        wait = 1.05 - (time.time() - _last_call)
        if wait > 0:
            time.sleep(wait)
        _last_call = time.time()


def _check(resp) -> dict | list | None:
    if resp.status_code == 429:
        raise IntegrationError("CJ: Rate-Limit erreicht (429). Bitte später erneut versuchen.")
    try:
        body = resp.json()
    except ValueError as exc:
        raise IntegrationError(f"CJ: ungültige Antwort (HTTP {resp.status_code})") from exc
    if not body.get("result", body.get("success")):
        raise IntegrationError(f"CJ: {body.get('message') or 'unbekannter Fehler'} (code {body.get('code')})")
    return body.get("data")


class CJClient:
    def __init__(self, session: Session):
        self.session = session
        self.api_key = get_secret(session, "cj_api_key")
        require(cj_api_key=self.api_key)

    # Tokens are valid ~180 days; CJ returns the same token for 24h, so cache it encrypted.
    def _token(self) -> str:
        raw = get_secret(self.session, "cj_access_token")
        if raw:
            try:
                data = json.loads(raw)
                exp = data.get("accessTokenExpiryDate", "")
                if data.get("apiKeyHash") == _key_hash(self.api_key) and exp and \
                        datetime.fromisoformat(exp[:19]) > datetime.now():
                    return data["accessToken"]
            except (ValueError, KeyError):
                pass
        _throttle()
        with client() as c:
            r = c.post(f"{BASE}/authentication/getAccessToken", json={"apiKey": self.api_key})
        data = _check(r) or {}
        data["apiKeyHash"] = _key_hash(self.api_key)
        set_secret(self.session, "cj_access_token", json.dumps(data))
        return data["accessToken"]

    def _get(self, path: str, params: dict) -> dict | list | None:
        _throttle()
        with client(headers={"CJ-Access-Token": self._token()}) as c:
            return _check(c.get(f"{BASE}{path}", params=params))

    def _post(self, path: str, body: dict) -> dict | list | None:
        _throttle()
        with client(headers={"CJ-Access-Token": self._token(), "platformToken": ""}) as c:
            return _check(c.post(f"{BASE}{path}", json=body))

    # ----------------------------------------------------------------- products
    def search(self, keyword: str, size: int = 20, page: int = 1) -> list[dict]:
        data = self._get("/product/listV2", {"keyWord": keyword, "page": page, "size": size,
                                              "features": "enable_category"}) or {}
        content = data.get("content") or []
        products = []
        for block in content:
            for p in block.get("productList", []) or []:
                products.append({
                    "pid": p.get("id") or p.get("pid"),
                    "title": p.get("nameEn") or p.get("productNameEn") or "",
                    "sku": p.get("sku", ""),
                    "image": p.get("bigImage") or p.get("productImage") or "",
                    "sell_price_usd": _price(p.get("sellPrice")),
                    "category": p.get("threeCategoryName") or p.get("oneCategoryName") or "",
                    "inventory": p.get("warehouseInventoryNum"),
                })
        return products

    def product(self, pid: str) -> dict:
        return self._get("/product/query", {"pid": pid}) or {}

    def stock_by_vid(self, vid: str) -> list[dict]:
        return self._get("/product/stock/queryByVid", {"vid": vid}) or []

    def freight(self, vid: str, dest: str = "DE", start: str = "CN", qty: int = 1) -> list[dict]:
        data = self._post("/logistic/freightCalculate", {
            "startCountryCode": start, "endCountryCode": dest,
            "products": [{"quantity": qty, "vid": vid}],
        }) or []
        out = []
        for opt in data:
            dmin, dmax = parse_days(opt.get("logisticAging", ""))
            out.append({"method": opt.get("logisticName", ""), "price_usd": _price(opt.get("logisticPrice")),
                        "days_min": dmin, "days_max": dmax, "raw_aging": opt.get("logisticAging", "")})
        return out

    # ----------------------------------------------------------------- orders
    def create_order(self, order: dict) -> dict:
        """payType 3 = create only. Payment stays with the user in the CJ dashboard."""
        body = dict(order)
        body.setdefault("payType", 3)
        return self._post("/shopping/order/createOrderV2", body) or {}

    def track(self, tracking_number: str) -> list[dict]:
        return self._get("/logistic/trackInfo", {"trackNumber": tracking_number}) or []


def _price(value) -> float | None:
    if value in (None, ""):
        return None
    try:
        # sellPrice may be "3.20" or a range "3.20 -- 4.10": take the lower bound.
        return float(str(value).split("--")[0].split("-")[0].strip())
    except ValueError:
        return None


def parse_days(aging: str) -> tuple[int | None, int | None]:
    nums = [int(n) for n in re.findall(r"\d+", aging or "")]
    if not nums:
        return None, None
    return min(nums), max(nums)


def test_connection(session: Session) -> str:
    CJClient(session)._token()
    return "Token erhalten – Verbindung OK"


def _key_hash(api_key: str) -> str:
    return hashlib.sha256(api_key.encode()).hexdigest()[:16]
