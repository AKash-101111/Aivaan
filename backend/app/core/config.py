import os
from dataclasses import dataclass, field
from dotenv import load_dotenv

load_dotenv()


def _parse_cors_origins(frontend_url: str, app_env: str) -> list[str]:
    origins = [
        origin.strip().rstrip("/")
        for origin in frontend_url.split(",")
        if origin.strip()
    ]
    if app_env != "production":
        for dev_origin in ("http://localhost:5173", "http://127.0.0.1:5173"):
            if dev_origin not in origins:
                origins.append(dev_origin)
    return origins or ["http://localhost:5173"]


@dataclass
class Settings:
    supabase_url: str = field(default_factory=lambda: os.getenv("SUPABASE_URL", "").strip())
    supabase_secret_key: str = field(
        default_factory=lambda: os.getenv("SUPABASE_SECRET_KEY", "").strip()
    )
    api_key_encryption_secret: str = field(
        default_factory=lambda: os.getenv("API_KEY_ENCRYPTION_SECRET", "").strip()
    )
    frontend_url: str = field(
        default_factory=lambda: os.getenv("FRONTEND_URL", "http://localhost:5173").strip()
    )
    app_env: str = field(default_factory=lambda: os.getenv("APP_ENV", "development").strip())
    gemini_model: str = field(
        default_factory=lambda: os.getenv("GEMINI_MODEL", "").strip()
    )
    gemini_api_version: str = field(
        default_factory=lambda: os.getenv("GEMINI_API_VERSION", "").strip()
    )
    gemini_timeout_seconds: float = field(
        default_factory=lambda: float(os.getenv("GEMINI_TIMEOUT_SECONDS", "45.0"))
    )
    gemini_max_retries: int = field(
        default_factory=lambda: max(0, min(int(os.getenv("GEMINI_MAX_RETRIES", "2")), 4))
    )
    gemini_max_output_tokens: int = 4096
    max_context_messages: int = 20
    max_message_length: int = 16000
    rate_limit_requests: int = 30
    rate_limit_window_seconds: int = 60

    @property
    def cors_origins(self) -> list[str]:
        return _parse_cors_origins(self.frontend_url, self.app_env)

    @property
    def is_supabase_configured(self) -> bool:
        return bool(
            self.supabase_url
            and self.supabase_secret_key
            and not self.supabase_url.startswith("your_")
            and not self.supabase_secret_key.startswith("your_")
        )


def get_settings() -> Settings:
    return Settings()
