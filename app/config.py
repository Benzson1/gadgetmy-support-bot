"""Settings read from environment variables. Secrets only come from env."""
import os
from dataclasses import dataclass


def _bool(value: str | None, default: bool = False) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def normalize_db_url(url: str) -> str:
    """Render/Heroku give `postgres://` URLs; SQLAlchemy needs the psycopg driver name."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


@dataclass(frozen=True)
class Settings:
    database_url: str
    anthropic_api_key: str
    llm_model: str
    admin_email: str
    admin_password: str
    cookie_secure: bool
    allowed_origins: tuple[str, ...]
    chat_rate_limit: int  # requests per minute per IP
    login_rate_limit: int  # attempts per minute per IP
    trusted_proxy_hops: int  # how many reverse proxies append to X-Forwarded-For (0 = use socket peer)

    @property
    def llm_mode(self) -> str:
        return "anthropic" if self.anthropic_api_key else "mock"


def get_settings() -> Settings:
    origins = os.getenv("ALLOWED_ORIGINS", "")
    return Settings(
        database_url=normalize_db_url(os.getenv("DATABASE_URL", "sqlite:///./gadgetmy.db")),
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY", "").strip(),
        llm_model=os.getenv("LLM_MODEL", "").strip() or "claude-haiku-5-5",
        admin_email=os.getenv("ADMIN_EMAIL", "").strip().lower(),
        admin_password=os.getenv("ADMIN_PASSWORD", ""),
        cookie_secure=_bool(os.getenv("COOKIE_SECURE"), default=False),
        allowed_origins=tuple(o.strip() for o in origins.split(",") if o.strip()),
        chat_rate_limit=int(os.getenv("CHAT_RATE_LIMIT", "20")),
        login_rate_limit=int(os.getenv("LOGIN_RATE_LIMIT", "10")),
        trusted_proxy_hops=int(os.getenv("TRUSTED_PROXY_HOPS", "0")),
    )
