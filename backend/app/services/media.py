"""Local, free media generation: ad creatives (Pillow) and short videos (FFmpeg)."""
from __future__ import annotations

import hashlib
import io
import shutil
import subprocess
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

from ..config import settings
from ..integrations.http import client

FORMATS = {"story": (1080, 1920), "square": (1080, 1080), "pin": (1000, 1500)}
FONT_CANDIDATES = [
    "C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial Bold.ttf",
]
MAX_DOWNLOAD = 8 * 1024 * 1024


def media_url(path: Path) -> str:
    return "/media/" + path.relative_to(settings.media_dir).as_posix()


def _font(size: int) -> ImageFont.FreeTypeFont:
    for cand in FONT_CANDIDATES:
        if Path(cand).exists():
            return ImageFont.truetype(cand, size)
    return ImageFont.load_default(size=size)


def _hex(c: str) -> tuple[int, int, int]:
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def fetch_image(url: str) -> Image.Image | None:
    if not url or not url.startswith("http"):
        return None
    cache = settings.media_dir / "cache" / (hashlib.sha256(url.encode()).hexdigest()[:24] + ".img")
    cache.parent.mkdir(parents=True, exist_ok=True)
    if not cache.exists():
        try:
            with client(timeout=20) as c, c.stream("GET", url) as r:
                if r.status_code != 200 or not r.headers.get("content-type", "").startswith("image/"):
                    return None
                buf = io.BytesIO()
                for chunk in r.iter_bytes():
                    buf.write(chunk)
                    if buf.tell() > MAX_DOWNLOAD:
                        return None
            cache.write_bytes(buf.getvalue())
        except Exception:
            return None
    try:
        return Image.open(cache).convert("RGB")
    except Exception:
        return None


def _placeholder(size: tuple[int, int], pal: dict, label: str) -> Image.Image:
    img = Image.new("RGB", size, _hex(pal.get("background", "#f4f4f5")))
    d = ImageDraw.Draw(img)
    w, h = size
    d.rounded_rectangle([w * 0.15, h * 0.15, w * 0.85, h * 0.85], radius=40, outline=_hex(pal.get("border", "#ddd")),
                        width=6)
    d.text((w / 2, h / 2), label[:1].upper(), font=_font(int(h * 0.25)), fill=_hex(pal.get("primary", "#333")),
           anchor="mm")
    d.text((w / 2, h * 0.8), "kein Produktbild", font=_font(28), fill=_hex(pal.get("muted", "#666")), anchor="mm")
    return img


def _wrap(draw, text, font, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        test = f"{cur} {w}".strip()
        if draw.textlength(test, font=font) <= max_w:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines[:4]


def creative(product_image_url: str, pal: dict, headline: str, sub: str = "", cta: str = "",
             fmt: str = "square", brand: str = "", out_dir: str = "creatives") -> Path:
    size = FORMATS[fmt]
    w, h = size
    canvas = Image.new("RGB", size, _hex(pal.get("background", "#ffffff")))
    src = fetch_image(product_image_url)
    img_box = (int(w * 0.08), int(h * 0.28), int(w * 0.92), int(h * 0.80))
    bw, bh = img_box[2] - img_box[0], img_box[3] - img_box[1]
    pic = ImageOps.contain(src, (bw, bh)) if src else _placeholder((bw, bh), pal, headline)
    card = Image.new("RGB", (bw, bh), (255, 255, 255))
    card.paste(pic, ((bw - pic.width) // 2, (bh - pic.height) // 2))
    mask = Image.new("L", (bw, bh), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, bw, bh], radius=36, fill=255)
    canvas.paste(card, img_box[:2], mask)

    d = ImageDraw.Draw(canvas)
    hfont = _font(int(w * 0.068))
    y = int(h * 0.07)
    for line in _wrap(d, headline, hfont, w * 0.84):
        d.text((w / 2, y), line, font=hfont, fill=_hex(pal.get("text", "#111")), anchor="ma")
        y += int(hfont.size * 1.15)
    if sub:
        sfont = _font(int(w * 0.036))
        for line in _wrap(d, sub, sfont, w * 0.84)[:2]:
            d.text((w / 2, y + 8), line, font=sfont, fill=_hex(pal.get("muted", "#555")), anchor="ma")
            y += int(sfont.size * 1.2)
    if cta:
        cfont = _font(int(w * 0.042))
        tw = d.textlength(cta, font=cfont)
        bx0, by0 = (w - tw) / 2 - 40, h * 0.845
        d.rounded_rectangle([bx0, by0, bx0 + tw + 80, by0 + cfont.size * 1.9], radius=60,
                            fill=_hex(pal.get("primary", "#111")))
        d.text((w / 2, by0 + cfont.size * 0.95), cta, font=cfont, fill=_hex(pal.get("primary_contrast", "#fff")),
               anchor="mm")
    if brand:
        d.text((w / 2, h * 0.965), brand, font=_font(int(w * 0.03)), fill=_hex(pal.get("muted", "#555")), anchor="mm")

    out = settings.media_dir / out_dir
    out.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(f"{product_image_url}{headline}{sub}{cta}{fmt}{pal}".encode()).hexdigest()[:16]
    path = out / f"{fmt}-{key}.png"
    canvas.save(path, optimize=True)
    return path


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def _text_frame(text: str, pal: dict, size=(1080, 1920), small: str = "") -> Image.Image:
    img = Image.new("RGB", size, _hex(pal.get("primary", "#111")))
    d = ImageDraw.Draw(img)
    font = _font(84)
    lines = _wrap(d, text, font, size[0] * 0.82)
    y = size[1] / 2 - len(lines) * 50
    for line in lines:
        d.text((size[0] / 2, y), line, font=font, fill=_hex(pal.get("primary_contrast", "#fff")), anchor="mm")
        y += 100
    if small:
        d.text((size[0] / 2, size[1] * 0.85), small, font=_font(44), fill=_hex(pal.get("primary_contrast", "#fff")),
               anchor="mm")
    return img


def render_video(post_id: int, hook: str, scenes: list[dict], image_urls: list[str], pal: dict,
                 brand: str, seconds_per_scene: float = 3.0) -> Path:
    """Vertical 1080x1920 MP4: hook card -> product scenes (Ken-Burns zoom) -> CTA card. No music
    (licensing); add trending audio inside the platform app when posting."""
    if not ffmpeg_available():
        raise RuntimeError("FFmpeg ist nicht installiert (https://ffmpeg.org/download.html)")
    work = settings.media_dir / "video" / f"post-{post_id}"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    frames: list[Path] = []
    first = work / "f00.png"
    _text_frame(hook, pal, small=brand).save(first)
    frames.append(first)
    urls = [u for u in image_urls if u] or [""]
    for i, scene in enumerate(scenes[:4]):
        overlay = scene.get("text_overlay", "") if isinstance(scene, dict) else str(scene)
        path = creative(urls[i % len(urls)], pal, overlay, fmt="story", brand=brand, out_dir=f"video/post-{post_id}")
        target = work / f"f{i + 1:02d}.png"
        path.replace(target)
        frames.append(target)
    last = work / f"f{len(frames):02d}.png"
    _text_frame("Link in Bio", pal, small=brand).save(last)
    frames.append(last)

    fps = 30
    n = int(seconds_per_scene * fps)
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    for f in frames:
        cmd += ["-loop", "1", "-t", str(seconds_per_scene), "-i", str(f)]
    parts = []
    for i in range(len(frames)):
        parts.append(f"[{i}:v]scale=1080:1920,zoompan=z='min(zoom+0.0009,1.08)':d={n}:"
                     f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps={fps},setsar=1[v{i}]")
    concat = "".join(f"[v{i}]" for i in range(len(frames))) + f"concat=n={len(frames)}:v=1:a=0,format=yuv420p[out]"
    out = settings.media_dir / "video" / f"post-{post_id}.mp4"
    cmd += ["-filter_complex", ";".join(parts + [concat]), "-map", "[out]", "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "23", "-movflags", "+faststart", str(out)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg-Fehler: {textwrap.shorten(proc.stderr, 400)}")
    return out
