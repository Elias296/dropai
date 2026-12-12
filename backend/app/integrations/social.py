"""Publishing to social platforms via official APIs. Only called from approved actions.

* Pinterest API v5  – create pin (access token + board id). Also: Trends endpoint.
* Facebook Graph API – photo post on a Page (page id + page access token).
* Instagram Graph API – image post (needs a *public* image URL -> DROPAI_PUBLIC_BASE_URL).
* YouTube Data API – video upload (OAuth client + refresh token).
* TikTok Content Posting API needs an audited app; until then DropAI exports a
  ready-to-post package (video + caption) instead of posting.
"""
from __future__ import annotations

import base64
import json
from pathlib import Path

from sqlmodel import Session

from ..security import get_secret
from .http import IntegrationError, client, require

GRAPH = "https://graph.facebook.com/v21.0"


# ------------------------------------------------------------------ Pinterest
def pinterest_create_pin(session: Session, title: str, description: str, link: str, image_path: Path) -> dict:
    token, board = get_secret(session, "pinterest_access_token"), get_secret(session, "pinterest_board_id")
    require(pinterest_access_token=token, pinterest_board_id=board)
    data = base64.b64encode(image_path.read_bytes()).decode()
    with client(headers={"Authorization": f"Bearer {token}"}) as c:
        r = c.post("https://api.pinterest.com/v5/pins", json={
            "board_id": board, "title": title[:100], "description": description[:500], "link": link,
            "media_source": {"source_type": "image_base64", "content_type": "image/png", "data": data},
        })
    if r.status_code not in (200, 201):
        raise IntegrationError(f"Pinterest HTTP {r.status_code}: {r.text[:300]}")
    return {"external_id": r.json().get("id", ""), "platform": "pinterest"}


def pinterest_trends(session: Session, region: str = "DE", trend_type: str = "growing") -> list[dict]:
    token = get_secret(session, "pinterest_access_token")
    require(pinterest_access_token=token)
    with client(headers={"Authorization": f"Bearer {token}"}) as c:
        r = c.get(f"https://api.pinterest.com/v5/trends/keywords/{region}/top/{trend_type}", params={"limit": 50})
    if r.status_code != 200:
        raise IntegrationError(f"Pinterest Trends HTTP {r.status_code}: {r.text[:300]}")
    return [{"keyword": t.get("keyword"), "growth_wow": t.get("pct_growth_wow"),
             "growth_mom": t.get("pct_growth_mom"), "growth_yoy": t.get("pct_growth_yoy")}
            for t in r.json().get("trends", [])]


# ------------------------------------------------------------------ Facebook / Instagram
def facebook_photo_post(session: Session, caption: str, image_path: Path) -> dict:
    page, token = get_secret(session, "meta_page_id"), get_secret(session, "meta_page_token")
    require(meta_page_id=page, meta_page_token=token)
    with client(timeout=60) as c:
        r = c.post(f"{GRAPH}/{page}/photos", data={"caption": caption, "access_token": token},
                   files={"source": (image_path.name, image_path.read_bytes(), "image/png")})
    if r.status_code != 200:
        raise IntegrationError(f"Facebook HTTP {r.status_code}: {r.text[:300]}")
    return {"external_id": r.json().get("post_id") or r.json().get("id", ""), "platform": "facebook"}


def instagram_image_post(session: Session, caption: str, public_image_url: str) -> dict:
    ig, token = get_secret(session, "instagram_user_id"), get_secret(session, "meta_page_token")
    require(instagram_user_id=ig, meta_page_token=token)
    if "127.0.0.1" in public_image_url or "localhost" in public_image_url:
        raise IntegrationError("Instagram braucht eine öffentlich erreichbare Bild-URL (DROPAI_PUBLIC_BASE_URL setzen).")
    with client(timeout=60) as c:
        r = c.post(f"{GRAPH}/{ig}/media", data={"image_url": public_image_url, "caption": caption,
                                                 "access_token": token})
        if r.status_code != 200:
            raise IntegrationError(f"Instagram Container HTTP {r.status_code}: {r.text[:300]}")
        creation = r.json()["id"]
        r2 = c.post(f"{GRAPH}/{ig}/media_publish", data={"creation_id": creation, "access_token": token})
    if r2.status_code != 200:
        raise IntegrationError(f"Instagram Publish HTTP {r2.status_code}: {r2.text[:300]}")
    return {"external_id": r2.json().get("id", ""), "platform": "instagram"}


# ------------------------------------------------------------------ YouTube upload
def youtube_upload(session: Session, title: str, description: str, video_path: Path, tags: list[str]) -> dict:
    cid = get_secret(session, "youtube_oauth_client_id")
    secret = get_secret(session, "youtube_oauth_client_secret")
    refresh = get_secret(session, "youtube_refresh_token")
    require(youtube_oauth_client_id=cid, youtube_oauth_client_secret=secret, youtube_refresh_token=refresh)
    with client(timeout=300) as c:
        tok = c.post("https://oauth2.googleapis.com/token", data={
            "client_id": cid, "client_secret": secret, "refresh_token": refresh, "grant_type": "refresh_token"})
        if tok.status_code != 200:
            raise IntegrationError(f"Google OAuth HTTP {tok.status_code}: {tok.text[:200]}")
        access = tok.json()["access_token"]
        meta = {"snippet": {"title": title[:100], "description": description[:4900], "tags": tags[:30],
                            "categoryId": "22"},
                "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}}
        boundary = "dropai-boundary"
        body = (f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{json.dumps(meta)}\r\n"
                f"--{boundary}\r\nContent-Type: video/mp4\r\n\r\n").encode() + video_path.read_bytes() + \
            f"\r\n--{boundary}--".encode()
        r = c.post("https://www.googleapis.com/upload/youtube/v3/videos",
                   params={"uploadType": "multipart", "part": "snippet,status"},
                   headers={"Authorization": f"Bearer {access}",
                            "Content-Type": f"multipart/related; boundary={boundary}"},
                   content=body)
    if r.status_code not in (200, 201):
        raise IntegrationError(f"YouTube Upload HTTP {r.status_code}: {r.text[:300]}")
    return {"external_id": r.json().get("id", ""), "platform": "youtube"}
