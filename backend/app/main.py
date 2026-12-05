"""Patch Advisor Agent API: a least-privilege LLM agent proposes patch plans, humans approve deployments."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.db import Base, SessionLocal, engine
from app.routers import audit, auth, evals, fleet, runs
from app.seed import seed_demo
from app.telemetry import setup_tracing

logging.basicConfig(level=logging.INFO)
setup_tracing()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Local development only. Production runs "alembic upgrade head" and the seed from CI.
    if settings.auto_create_tables:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    if settings.seed_demo_data:
        async with SessionLocal() as db:
            await seed_demo(db, with_runs=True)
    yield


app = FastAPI(
    title="Patch Advisor Agent API",
    version="1.0.0",
    description="An LLM agent reads a simulated endpoint inventory and vulnerability feed through read-only, "
    "tenant-scoped tools and proposes a patch plan as structured output. Deployments run only after a human "
    "approval; sensitive data is redacted before any model call; every tool call is logged.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=settings.cors_origin_regex or None,
    allow_methods=["*"],
    allow_headers=["*"],
)

for router in (auth.router, fleet.router, runs.router, audit.router, evals.router):
    app.include_router(router)


@app.get("/health", tags=["health"])
async def health() -> dict[str, str]:
    return {"status": "ok"}
