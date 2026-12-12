"""Brand generation: names (+ domain/trademark pre-check), WCAG-checked palette, SVG logo."""
from __future__ import annotations

import colorsys
import hashlib
import random
import re
from html import escape

from ..integrations.public_data import domain_status
from .compliance import BRANDS

SUFFIXES = ["ly", "io", "ora", "nest", "haus", "werk", "loop", "nova", "hive", "craft", "lane", "mint", "kit"]
PREFIXES = ["", "my", "go", "the", "neo", "via"]
NICHE_HUES = {"pet": 28, "home": 160, "kitchen": 14, "fitness": 200, "beauty": 330, "tech": 222,
              "outdoor": 120, "car": 210, "baby": 190, "kids": 45, "office": 240, "garden": 105}


def _roots(niche: str) -> list[str]:
    words = [w for w in re.findall(r"[a-zäöü]+", niche.lower()) if len(w) > 2]
    table = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue"})
    roots = set()
    for w in words or ["shop"]:
        w = w.translate(table)
        roots.update({w[:4], w[:5], w})
    return sorted(r for r in roots if len(r) >= 3)


def name_ideas(niche: str, count: int = 8, check_domains: bool = True) -> list[dict]:
    rnd = random.Random(hashlib.sha256(niche.encode()).hexdigest())
    roots = _roots(niche)
    pool = set()
    while len(pool) < count * 3 and len(pool) < 200:
        name = f"{rnd.choice(PREFIXES)}{rnd.choice(roots)}{rnd.choice(SUFFIXES)}"
        if 5 <= len(name) <= 12:
            pool.add(name)
    ideas = []
    for raw in sorted(pool, key=lambda _: rnd.random())[:count]:
        conflict = [b for b in BRANDS if b.replace(" ", "") in raw]
        item = {"name": raw.capitalize(), "trademark_conflict": conflict,
                "trademark_check": f"https://register.dpma.de/DPMAregister/marke/basis?marke={raw}",
                "euipo_check": "https://www.tmdn.org/tmview/",
                "domains": {}}
        if check_domains:
            for tld in ("com", "de"):
                st = domain_status(f"{raw}.{tld}")
                item["domains"][tld] = st.get("registered")
        ideas.append(item)
    return ideas


# --------------------------------------------------------------------------- colour
def _hex(rgb) -> str:
    return "#" + "".join(f"{round(c * 255):02x}" for c in rgb)


def _rgb(hexcode: str):
    h = hexcode.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def _lum(hexcode: str) -> float:
    def ch(c):
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(c) for c in _rgb(hexcode))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return round((la + 0.05) / (lb + 0.05), 2)


def _hls(h, l, s) -> str:  # noqa: E741
    return _hex(colorsys.hls_to_rgb(h / 360, l, s))


def palette(niche: str, hue: float | None = None) -> dict:
    if hue is None:
        hue = next((v for k, v in NICHE_HUES.items() if k in niche.lower()),
                   int(hashlib.sha256(niche.encode()).hexdigest(), 16) % 360)
    primary_l = 0.42
    primary = _hls(hue, primary_l, 0.62)
    while contrast(primary, "#ffffff") < 4.5 and primary_l > 0.15:  # button text must be readable
        primary_l -= 0.03
        primary = _hls(hue, primary_l, 0.62)
    pal = {
        "primary": primary,
        "primary_contrast": "#ffffff",
        "accent": _hls((hue + 150) % 360, 0.55, 0.7),
        "background": _hls(hue, 0.98, 0.25),
        "surface": "#ffffff",
        "text": _hls(hue, 0.12, 0.25),
        "muted": _hls(hue, 0.40, 0.10),
        "border": _hls(hue, 0.88, 0.15),
        "hue": hue,
    }
    pal["checks"] = {
        "text_on_background": contrast(pal["text"], pal["background"]),
        "button_text_on_primary": contrast(pal["primary_contrast"], pal["primary"]),
        "muted_on_surface": contrast(pal["muted"], pal["surface"]),
    }
    pal["wcag_aa"] = all(v >= 4.5 for v in pal["checks"].values())
    return pal


def logo_svg(name: str, pal: dict) -> str:
    initial = escape(name[:1].upper())
    safe = escape(name)
    width = 64 + 22 * len(name)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 64" width="{width}" height="64" '
        f'role="img" aria-label="{safe}">'
        f'<rect x="4" y="4" width="56" height="56" rx="16" fill="{pal["primary"]}"/>'
        f'<circle cx="46" cy="18" r="6" fill="{pal["accent"]}"/>'
        f'<text x="32" y="44" text-anchor="middle" font-family="Inter,Segoe UI,Arial,sans-serif" '
        f'font-size="32" font-weight="800" fill="{pal["primary_contrast"]}">{initial}</text>'
        f'<text x="72" y="42" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="28" font-weight="700" '
        f'letter-spacing="-0.5" fill="{pal["text"]}">{safe}</text></svg>'
    )


def build_brand(name: str, niche: str, tagline: str = "") -> dict:
    pal = palette(niche)
    return {"name": name, "tagline": tagline, "palette": pal, "logo_svg": logo_svg(name, pal),
            "font": "Inter, Segoe UI, system-ui, sans-serif"}
