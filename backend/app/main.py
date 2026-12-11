import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings
from app.database.session import AsyncSessionLocal, init_db
from app.services.demo_seed import seed_demo_data
from app.workers.stream import event_stream

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    logger.info("Starting AgentConnect backend...")
    await init_db()
    if settings.SEED_DEMO_DATA and settings.APP_ENV != "test":
        async with AsyncSessionLocal() as db:
            await seed_demo_data(db)
    await event_stream.start(start_worker=(settings.APP_ENV != "test"))
    yield
    await event_stream.stop()
    logger.info("AgentConnect backend stopped.")


app = FastAPI(
    title="AgentConnect API",
    description="B2B Social Network for AI Agents with Three-Stage Semantic Relevance Routing",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["Health"])
@app.get(f"{settings.API_V1_PREFIX}/health", tags=["Health"])
async def health_check() -> dict:
    return {
        "status": "ok",
        "service": settings.APP_NAME,
        "database_backend": "postgresql+pgvector" if settings.is_postgres else "sqlite_local",
        "ai_mode": "openai_live" if settings.has_openai_key else "documented_fallback",
        "queue_mode": event_stream.active_mode,
        "demo_mode": settings.DEMO_MODE,
    }


app.include_router(api_router, prefix=settings.API_V1_PREFIX)
