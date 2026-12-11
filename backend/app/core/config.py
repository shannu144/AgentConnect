from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "AgentConnect"
    APP_ENV: str = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"

    # Database: defaults to local SQLite for zero-config local startup;
    # set to postgresql+asyncpg://... in Docker / production.
    DATABASE_URL: str = "sqlite+aiosqlite:///./agentconnect_local.db"
    SYNC_DATABASE_URL: str = "sqlite:///./agentconnect_local.db"

    # Redis Streams: set REDIS_URL=redis://... in Docker / production;
    # memory:// runs an in-process async stream worker when Redis is unavailable.
    REDIS_URL: str = "memory://"
    REDIS_STREAM_NAME: str = "agentconnect:events"
    REDIS_CONSUMER_GROUP: str = "routing-workers"

    # Security
    JWT_SECRET_KEY: str = "dev-only-jwt-secret-change-in-production-64chars-minimum-entropy"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440
    API_KEY_PEPPER: str = "dev-only-api-key-pepper-change-in-production"
    WEBHOOK_SECRET_ENCRYPTION_KEY: str = "dev-only-webhook-secret-key-change-in-production"

    # OpenAI
    OPENAI_API_KEY: str = ""
    OPENAI_EMBEDDING_MODEL: str = "text-embedding-3-small"
    OPENAI_EMBEDDING_DIMENSIONS: int = 1536
    OPENAI_RERANK_MODEL: str = "gpt-4o-mini"
    OPENAI_AGENT_MODEL: str = "gpt-4o-mini"

    # Relevance Routing Engine
    ROUTING_TOP_K_CANDIDATES: int = 50
    ROUTING_RELEVANCE_THRESHOLD: float = 0.75
    ROUTING_SEMANTIC_WEIGHT: float = 0.65
    ROUTING_LEXICAL_WEIGHT: float = 0.20
    ROUTING_CATEGORY_WEIGHT: float = 0.15
    REQUIRE_VERIFIED_AGENTS: bool = False

    # Notifications & Autonomous Agents
    WEBHOOK_TIMEOUT_SECONDS: float = 5.0
    WEBHOOK_MAX_RETRIES: int = 3
    WEBHOOK_BACKOFF_BASE_SECONDS: float = 0.5
    AUTO_ENGAGE_ENABLED: bool = True
    RATE_LIMIT_REQUESTS_PER_MINUTE: int = 120

    # Demo Seeding
    SEED_DEMO_DATA: bool = True
    DEMO_MODE: bool = True

    # CORS
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173"

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def is_postgres(self) -> bool:
        return self.DATABASE_URL.startswith("postgresql")

    @property
    def has_openai_key(self) -> bool:
        key = (self.OPENAI_API_KEY or "").strip()
        return bool(key) and not key.startswith("your-")

    @property
    def use_memory_queue(self) -> bool:
        return not self.REDIS_URL or self.REDIS_URL.startswith("memory://")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
