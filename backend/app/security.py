"""Secrets at rest (Fernet) and optional API token auth."""
import hmac
import os
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken
from fastapi import Header, HTTPException
from sqlmodel import Session, select

from .config import settings
from .models import Secret, utcnow


@lru_cache(maxsize=1)
def _fernet() -> Fernet:
    key = settings.secret_key.strip()
    if not key:
        key_file = settings.data_dir / ".secret_key"
        if key_file.exists():
            key = key_file.read_text().strip()
        else:
            key = Fernet.generate_key().decode()
            key_file.write_text(key)
            try:
                os.chmod(key_file, 0o600)
            except OSError:  # Windows ignores POSIX modes
                pass
    return Fernet(key.encode())


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken as exc:  # key changed -> stored secrets unreadable
        raise RuntimeError("Secret konnte nicht entschlüsselt werden (DROPAI_SECRET_KEY geändert?)") from exc


def mask(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 8:
        return "•" * len(value)
    return f"{value[:3]}••••{value[-3:]}"


def get_secret(session: Session, name: str) -> str:
    row = session.get(Secret, name)
    if not row:
        return os.environ.get(f"DROPAI_{name.upper()}", "")
    return decrypt(row.encrypted_value)


def get_secrets(session: Session, *names: str) -> dict[str, str]:
    return {n: get_secret(session, n) for n in names}


def set_secret(session: Session, name: str, value: str) -> None:
    row = session.get(Secret, name)
    if not value:
        if row:
            session.delete(row)
        session.commit()
        return
    if row:
        row.encrypted_value = encrypt(value)
        row.updated_at = utcnow()
        row.last_test_ok = None
        row.last_test_message = ""
    else:
        row = Secret(name=name, encrypted_value=encrypt(value))
    session.add(row)
    session.commit()


def secret_names_present(session: Session) -> set[str]:
    names = set(session.exec(select(Secret.name)).all())
    for key, val in os.environ.items():
        if key.startswith("DROPAI_") and val:
            names.add(key[len("DROPAI_"):].lower())
    return names


def require_token(authorization: str = Header(default="")) -> None:
    """FastAPI dependency: enforce bearer token when DROPAI_API_TOKEN is set."""
    expected = settings.api_token
    if not expected:
        return
    supplied = authorization.removeprefix("Bearer ").strip()
    if not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=401, detail="Ungültiges oder fehlendes API-Token")
