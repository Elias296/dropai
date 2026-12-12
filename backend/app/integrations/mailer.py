"""E-mail via SMTP (send) and IMAP (support inbox). Standard library only."""
from __future__ import annotations

import email
import imaplib
import smtplib
import ssl
from email.header import decode_header, make_header
from email.message import EmailMessage
from email.utils import parseaddr

from sqlmodel import Session

from ..security import get_secret
from .http import IntegrationError, require


def _smtp_cfg(session: Session) -> dict:
    cfg = {k: get_secret(session, f"smtp_{k}") for k in ("host", "port", "user", "password", "from")}
    require(smtp_host=cfg["host"], smtp_user=cfg["user"], smtp_password=cfg["password"])
    cfg["port"] = int(cfg["port"] or 587)
    cfg["from"] = cfg["from"] or cfg["user"]
    return cfg


def send_email(session: Session, to: str, subject: str, body: str) -> dict:
    cfg = _smtp_cfg(session)
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = cfg["from"], to, subject
    msg.set_content(body)
    try:
        if cfg["port"] == 465:
            with smtplib.SMTP_SSL(cfg["host"], 465, context=ssl.create_default_context(), timeout=30) as s:
                s.login(cfg["user"], cfg["password"])
                s.send_message(msg)
        else:
            with smtplib.SMTP(cfg["host"], cfg["port"], timeout=30) as s:
                s.starttls(context=ssl.create_default_context())
                s.login(cfg["user"], cfg["password"])
                s.send_message(msg)
    except (smtplib.SMTPException, OSError) as exc:
        raise IntegrationError(f"SMTP-Fehler: {exc}") from exc
    return {"sent_to": to}


def smtp_test(session: Session) -> str:
    cfg = _smtp_cfg(session)
    try:
        with smtplib.SMTP(cfg["host"], cfg["port"], timeout=20) as s:
            if cfg["port"] != 465:
                s.starttls(context=ssl.create_default_context())
            s.login(cfg["user"], cfg["password"])
    except (smtplib.SMTPException, OSError) as exc:
        raise IntegrationError(f"SMTP-Login fehlgeschlagen: {exc}") from exc
    return "SMTP-Login OK"


def _text(part) -> str:
    payload = part.get_payload(decode=True) or b""
    return payload.decode(part.get_content_charset() or "utf-8", errors="replace")


def fetch_unseen(session: Session, limit: int = 20) -> list[dict]:
    host, user, pw = (get_secret(session, n) for n in ("imap_host", "imap_user", "imap_password"))
    require(imap_host=host, imap_user=user, imap_password=pw)
    out = []
    try:
        with imaplib.IMAP4_SSL(host) as box:
            box.login(user, pw)
            box.select("INBOX")
            _, ids = box.search(None, "UNSEEN")
            for mid in ids[0].split()[:limit]:
                _, data = box.fetch(mid, "(RFC822)")
                msg = email.message_from_bytes(data[0][1])
                body = ""
                if msg.is_multipart():
                    for part in msg.walk():
                        if part.get_content_type() == "text/plain":
                            body = _text(part)
                            break
                else:
                    body = _text(msg)
                name, addr = parseaddr(msg.get("From", ""))
                out.append({"from_email": addr, "from_name": str(make_header(decode_header(name or ""))),
                            "subject": str(make_header(decode_header(msg.get("Subject", "")))),
                            "body": body[:8000]})
    except (imaplib.IMAP4.error, OSError) as exc:
        raise IntegrationError(f"IMAP-Fehler: {exc}") from exc
    return out
