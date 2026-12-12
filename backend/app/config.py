"""Process-level configuration (environment variables, prefix DROPAI_).

Business settings that the user edits in the dashboard live in the database
(see services/app_settings.py). API keys live encrypted in the database
(see security.py) and are never returned in plain text.
"""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BASE_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(ROOT_DIR / ".env", BASE_DIR / ".env"),
        env_prefix="DROPAI_",
        extra="ignore",
    )

    data_dir: Path = BASE_DIR / "data"
    database_url: str = ""
    # Fernet key for encrypting API keys at rest. Generated on first start if empty.
    secret_key: str = ""
    # If set, every /api request needs "Authorization: Bearer <token>".
    api_token: str = ""
    host: str = "127.0.0.1"
    port: int = 8000
    # Public URL of this backend (needed for Instagram image URLs, Stripe redirects, webhooks).
    public_base_url: str = "http://127.0.0.1:8000"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000,https://elias296.github.io"
    scheduler_enabled: bool = True
    scheduler_tick_seconds: int = 30
    http_user_agent: str = "DropAI/0.1 (self-hosted dropshipping assistant)"

    @property
    def db_url(self) -> str:
        if self.database_url:
            return self.database_url
        return f"sqlite:///{(self.data_dir / 'dropai.db').as_posix()}"

    @property
    def media_dir(self) -> Path:
        return self.data_dir / "media"


settings = Settings()
settings.data_dir.mkdir(parents=True, exist_ok=True)
settings.media_dir.mkdir(parents=True, exist_ok=True)
