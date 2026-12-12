import threading
import time
from functools import wraps

import httpx

from ..config import settings


class IntegrationError(Exception):
    """An external API returned an error or could not be reached."""


class NotConfigured(IntegrationError):
    """Required API credentials are missing."""


def client(timeout: float = 20.0, **kwargs) -> httpx.Client:
    headers = {"User-Agent": settings.http_user_agent}
    headers.update(kwargs.pop("headers", {}))
    return httpx.Client(timeout=timeout, headers=headers, follow_redirects=True, **kwargs)


def require(**values: str) -> None:
    missing = [k for k, v in values.items() if not v]
    if missing:
        raise NotConfigured(f"Fehlende Zugangsdaten: {', '.join(missing)} (Settings → Integrationen)")


_cache: dict = {}
_lock = threading.Lock()


def ttl_cache(seconds: int):
    """Tiny in-memory cache so dashboards don't hammer free public APIs."""

    def deco(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            key = (fn.__module__, fn.__name__, args, tuple(sorted(kwargs.items())))
            now = time.time()
            with _lock:
                hit = _cache.get(key)
                if hit and now - hit[0] < seconds:
                    return hit[1]
            value = fn(*args, **kwargs)
            with _lock:
                _cache[key] = (now, value)
            return value

        wrapper.cache_clear = lambda: _cache.clear()  # type: ignore[attr-defined]
        return wrapper

    return deco
