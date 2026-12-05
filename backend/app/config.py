"""Application settings, read from environment variables (or a local .env file)."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

APP_DIR = Path(__file__).resolve().parent
BACKEND_DIR = APP_DIR.parent


def normalize_database_url(url: str) -> str:
    """Turn a plain Postgres URL (as hosting providers give it) into an asyncpg URL.

    Neon and most hosts hand out ``postgresql://...?sslmode=require&channel_binding=require``.
    SQLAlchemy needs the ``postgresql+asyncpg://`` scheme, and asyncpg expects ``ssl=require``
    instead of libpq's ``sslmode`` / ``channel_binding`` options.
    """
    if url.startswith("postgres://"):
        url = "postgresql://" + url.removeprefix("postgres://")
    if url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url.removeprefix("postgresql://")

    if url.startswith("postgresql+asyncpg://") and "?" in url:
        base, query = url.split("?", 1)
        params = [p for p in query.split("&") if not p.startswith(("sslmode=", "channel_binding="))]
        if "sslmode=require" in query:
            params.append("ssl=require")
        url = base + ("?" + "&".join(params) if params else "")
    return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # SQLite works out of the box for local dev; PostgreSQL in Docker, CI and production.
    database_url: str = "sqlite+aiosqlite:///./patch_advisor.db"
    db_pool: bool = True  # tests switch pooling off because every test gets a fresh event loop

    jwt_secret: str = "dev-only-secret-change-me-in-production"
    jwt_expire_minutes: int = 8 * 60
    bcrypt_rounds: int = 12

    cors_origins: str = "http://localhost:3000"
    cors_origin_regex: str = ""  # e.g. Vercel preview deployments

    # Local dev convenience: create tables and demo data on start. Production runs Alembic + seed in CI.
    auto_create_tables: bool = False
    seed_demo_data: bool = False

    # Models. Without keys (and on the public demo) the agent replays recorded responses.
    default_model: str = "gemini-3.5-flash-lite"
    live_models: bool = False  # allow the API to call a live model when no recording matches
    gemini_api_key: str = ""
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"  # any OpenAI-compatible API
    model_request_limit: int = 8  # hard stop for one agent run

    data_dir: Path = APP_DIR / "data"
    evals_dir: Path = BACKEND_DIR / "evals"
    cassettes_dir: Path = BACKEND_DIR / "evals" / "cassettes"

    # OpenTelemetry: spans go to this OTLP/HTTP endpoint when set (e.g. Jaeger in docker compose).
    otel_exporter_otlp_endpoint: str = ""
    otel_service_name: str = "patch-advisor-agent"

    @property
    def async_database_url(self) -> str:
        return normalize_database_url(self.database_url)

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
