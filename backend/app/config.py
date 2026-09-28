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
    ollama_api_key: str = os.getenv("OLLAMA_API_KEY", "")
    ollama_cloud_mode: bool = os.getenv("OLLAMA_CLOUD_MODE", "false").lower() == "true"
    ollama_timeout_seconds: float = float(os.getenv("OLLAMA_TIMEOUT_SECONDS", "10"))
    general_model: str = os.getenv("GENERAL_MODEL", "ministral-3:8b")
    coding_model: str = os.getenv("CODING_MODEL", "deepseek-coder-v2:16b")
    analysis_model: str = os.getenv("ANALYSIS_MODEL", "gpt-oss:120b-cloud")
    clarification_model_migration: str = os.getenv("CLARIFICATION_MODEL_MIGRATION", "gpt-oss:20b-cloud")
    migration_analysis_model: str = os.getenv("MIGRATION_ANALYSIS_MODEL", "gpt-oss:120b-cloud")
    code_migration_model: str = os.getenv("CODE_MIGRATION_MODEL", "gpt-oss:120b-cloud")
    behavior_comparison_model: str = os.getenv("BEHAVIOR_COMPARISON_MODEL", "gpt-oss:120b-cloud")
    report_model_migration: str = os.getenv("REPORT_MODEL_MIGRATION", "gpt-oss:20b-cloud")
    sandbox_image: str = os.getenv("SANDBOX_IMAGE", "orchestai-python-sandbox:latest")
    compiler_sandbox_image: str = os.getenv("COMPILER_SANDBOX_IMAGE", "orchestai-compiler-sandbox:latest")
    software_test_file_timeout_seconds: int = int(os.getenv("SOFTWARE_TEST_FILE_TIMEOUT_SECONDS", "120"))
    software_test_suite_timeout_seconds: int = int(os.getenv("SOFTWARE_TEST_SUITE_TIMEOUT_SECONDS", "600"))
    search_provider: str = os.getenv("SEARCH_PROVIDER", "disabled").lower()
    exa_api_key: str = os.getenv("EXA_API_KEY", "")
    search_max_results: int = int(os.getenv("SEARCH_MAX_RESULTS", "5"))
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
    automatic_queue_enabled: bool = os.getenv("AUTOMATIC_QUEUE_ENABLED", "true").lower() == "true"
    cors_origins: tuple[str, ...] = _csv(
        os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
    )


settings = Settings()
