from dataclasses import dataclass
import os

from dotenv import load_dotenv


load_dotenv()


def _csv(value: str) -> tuple[str, ...]:
    return tuple(item.strip() for item in value.split(",") if item.strip())


@dataclass(frozen=True)
class Settings:
    app_name: str = os.getenv("APP_NAME", "OrchestAI API")
    app_version: str = os.getenv("APP_VERSION", "0.1.0")
    environment: str = os.getenv("APP_ENV", "development")
    ollama_base_url: str = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
    ollama_timeout_seconds: float = float(os.getenv("OLLAMA_TIMEOUT_SECONDS", "10"))
    general_model: str = os.getenv("GENERAL_MODEL", "ministral-3:8b")
    coding_model: str = os.getenv("CODING_MODEL", "deepseek-coder-v2:16b")
    database_url: str | None = os.getenv("DATABASE_URL")
    db_host: str = os.getenv("DB_HOST", "127.0.0.1")
    db_port: int = int(os.getenv("DB_PORT", "5432"))
    db_name: str = os.getenv("DB_NAME", "orchestai")
    db_user: str = os.getenv("DB_USER", "postgres")
    db_password: str = os.getenv("DB_PASSWORD", "")
    session_secret: str = os.getenv("SESSION_SECRET", "development-only-change-this-secret")
    session_cookie_name: str = os.getenv("SESSION_COOKIE_NAME", "orchestai_session")
    session_lifetime_hours: int = int(os.getenv("SESSION_LIFETIME_HOURS", "24"))
    secure_cookies: bool = os.getenv("SECURE_COOKIES", "false").lower() == "true"
    enable_demo_account: bool = os.getenv("ENABLE_DEMO_ACCOUNT", "false").lower() == "true"
    cors_origins: tuple[str, ...] = _csv(
        os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
    )


settings = Settings()
