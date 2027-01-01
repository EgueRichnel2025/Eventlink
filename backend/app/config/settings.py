"""
Configuration centralisée de l'application EventLink.

Toutes les valeurs sensibles ou dépendantes de l'environnement doivent être
lues ici, jamais codées en dur ailleurs dans le projet.
"""

import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def _load_gemini_api_key() -> str:
    """Read Gemini credentials from the environment or a private local key file."""
    direct_key = os.getenv("GEMINI_API_KEY", "").strip()
    if direct_key:
        return direct_key

    key_path = Path(
        os.getenv(
            "GEMINI_API_KEY_FILE",
            "~/.config/eventlink/gemini-api.key",
        )
    ).expanduser()
    try:
        if key_path.stat().st_mode & 0o077:
            return ""
        return key_path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


class Settings:
    """Regroupe toute la configuration lue depuis les variables d'environnement."""

    # MongoDB
    MONGODB_URI: str = os.getenv(
        "MONGODB_URI",
        "mongodb://localhost:27017",
    )
    MONGODB_DB_NAME: str = os.getenv(
        "MONGODB_DB_NAME",
        "eventlink",
    )

    # JWT
    JWT_SECRET_KEY: str = os.getenv(
        "JWT_SECRET_KEY",
        "insecure-dev-secret-change-me",
    )
    JWT_ALGORITHM: str = os.getenv(
        "JWT_ALGORITHM",
        "HS256",
    )
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(
        os.getenv(
            "ACCESS_TOKEN_EXPIRE_MINUTES",
            "60",
        )
    )
    REFRESH_TOKEN_EXPIRE_DAYS: int = int(
        os.getenv(
            "REFRESH_TOKEN_EXPIRE_DAYS",
            "365",
        )
    )

    # Supabase Storage (les identifiants restent exclusivement côté backend)
    SUPABASE_URL: str = os.getenv("SUPABASE_URL", "").rstrip("/")
    SUPABASE_SECRET_KEY: str = os.getenv("SUPABASE_SECRET_KEY") or os.getenv(
        "SUPABASE_SERVICE_ROLE_KEY", ""
    )
    SUPABASE_STORAGE_BUCKET: str = os.getenv(
        "SUPABASE_STORAGE_BUCKET",
        "eventlink-media",
    )
    SUPABASE_STORAGE_TIMEOUT_SECONDS: float = float(
        os.getenv("SUPABASE_STORAGE_TIMEOUT_SECONDS", "30")
    )

    # Opportunity Agent (internal server-to-server proxy)
    OPPORTUNITY_AGENT_BASE_URL: str = os.getenv(
        "OPPORTUNITY_AGENT_BASE_URL",
        "http://127.0.0.1:8100",
    ).rstrip("/")
    OPPORTUNITY_AGENT_TIMEOUT_SECONDS: float = float(
        os.getenv("OPPORTUNITY_AGENT_TIMEOUT_SECONDS", "8")
    )
    OPPORTUNITY_AGENT_SERVICE_TOKEN: str = os.getenv(
        "OPPORTUNITY_AGENT_SERVICE_TOKEN",
        "",
    ).strip()
    # Source ID returned by Opportunity Agent after registering and approving Tavily.
    # Empty keeps external Web discovery disabled without affecting catalog search.
    OPPORTUNITY_AGENT_WEB_SEARCH_SOURCE_ID: str = os.getenv(
        "OPPORTUNITY_AGENT_WEB_SEARCH_SOURCE_ID",
        "",
    ).strip()
    # Direct X Recent Search is a separate governed provider. Keep it disabled until
    # governance approval and an explicit per-search budget decision are in place.
    OPPORTUNITY_AGENT_X_SEARCH_SOURCE_ID: str = os.getenv(
        "OPPORTUNITY_AGENT_X_SEARCH_SOURCE_ID",
        "",
    ).strip()
    OPPORTUNITY_AGENT_X_SEARCH_ENABLED: bool = os.getenv(
        "OPPORTUNITY_AGENT_X_SEARCH_ENABLED",
        "false",
    ).strip().lower() in {"1", "true", "yes", "on"}
    # edX discovery calls the approved Course Catalog API only when a user searches
    # for training. It is deliberately off until API credentials and source governance
    # approval are configured on Opportunity Agent.
    OPPORTUNITY_AGENT_EDX_DISCOVERY_ENABLED: bool = os.getenv(
        "OPPORTUNITY_AGENT_EDX_DISCOVERY_ENABLED",
        "false",
    ).strip().lower() in {"1", "true", "yes", "on"}
    # On-demand official-page inspection is opt-in. The upstream service must
    # enforce an exact host allowlist and return only approved factual metadata.
    OPPORTUNITY_AGENT_OFFICIAL_PAGE_INSPECTION_ENABLED: bool = os.getenv(
        "OPPORTUNITY_AGENT_OFFICIAL_PAGE_INSPECTION_ENABLED",
        "false",
    ).strip().lower() in {"1", "true", "yes", "on"}
    OPPORTUNITY_WATCH_MONITOR_ENABLED: bool = os.getenv(
        "OPPORTUNITY_WATCH_MONITOR_ENABLED", "false"
    ).strip().lower() in {"1", "true", "yes", "on"}
    OPPORTUNITY_WATCH_MONITOR_INTERVAL_SECONDS: int = int(
        os.getenv("OPPORTUNITY_WATCH_MONITOR_INTERVAL_SECONDS", "21600")
    )

    # Akin reasoning provider (disabled by default; no key or paid API required)
    AKIN_LLM_PROVIDER: str = os.getenv("AKIN_LLM_PROVIDER", "none").strip().lower()
    AKIN_LLM_MODEL: str = os.getenv("AKIN_LLM_MODEL", "gemini-3.5-flash-lite").strip()
    GEMINI_API_KEY: str = _load_gemini_api_key()
    AKIN_LLM_TIMEOUT_SECONDS: float = float(os.getenv("AKIN_LLM_TIMEOUT_SECONDS", "20"))

    # Firebase Cloud Messaging (optionnel)
    FIREBASE_CREDENTIALS_PATH: str = os.getenv(
        "FIREBASE_CREDENTIALS_PATH",
        "",
    )

    # CORS
    CORS_ORIGINS: list[str] = (
        ["*"]
        if os.getenv("CORS_ORIGINS", "*") == "*"
        else os.getenv(
            "CORS_ORIGINS",
            "",
        ).split(",")
    )

    # App
    ENV: str = os.getenv(
        "ENV",
        "development",
    )

    # Email / SMTP Brevo
    EMAIL_HOST: str = os.getenv(
        "EMAIL_HOST",
        "smtp-relay.brevo.com",
    )
    EMAIL_PORT: int = int(
        os.getenv(
            "EMAIL_PORT",
            "587",
        )
    )
    EMAIL_USERNAME: str = os.getenv(
        "EMAIL_USERNAME",
        "",
    )
    EMAIL_PASSWORD: str = os.getenv(
        "EMAIL_PASSWORD",
        "",
    )
    EMAIL_FROM: str = os.getenv(
        "EMAIL_FROM",
        "",
    )
    EMAIL_FROM_NAME: str = os.getenv(
        "EMAIL_FROM_NAME",
        "EventLink",
    )

    # Vérification par email
    EMAIL_VERIFICATION_CODE_EXPIRE_MINUTES: int = int(
        os.getenv(
            "EMAIL_VERIFICATION_CODE_EXPIRE_MINUTES",
            "10",
        )
    )

    # Token temporaire de réinitialisation du mot de passe
    PASSWORD_RESET_TOKEN_EXPIRE_MINUTES: int = int(
        os.getenv(
            "PASSWORD_RESET_TOKEN_EXPIRE_MINUTES",
            "10",
        )
    )

    @property
    def is_production(self) -> bool:
        return self.ENV.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    """Retourne une instance mise en cache des settings."""

    return Settings()


settings = get_settings()
