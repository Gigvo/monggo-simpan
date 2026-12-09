"""FastAPI application entrypoint for Monggo Simpan Control Plane."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest

from app.config import settings
from app.database import Base, engine
from app.routers import admin, auth, backup, billing, buckets, compliance, keys, objects
from app.security import RateLimitMiddleware

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

REQUEST_COUNTER = Counter("monggo_cp_health_checks_total", "Total health check calls")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize relational tables on startup and dispose DB pool on shutdown."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


def create_app() -> FastAPI:
    """Construct configured FastAPI application."""
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )
    application.add_middleware(RateLimitMiddleware, max_requests_per_minute=settings.rate_limit_per_minute)

    api_prefix = "/api/v1"
    application.include_router(auth.router, prefix=api_prefix)
    application.include_router(buckets.router, prefix=api_prefix)
    application.include_router(objects.router, prefix=api_prefix)
    application.include_router(keys.router, prefix=api_prefix)
    application.include_router(backup.router, prefix=api_prefix)
    application.include_router(billing.router, prefix=api_prefix)
    application.include_router(compliance.router, prefix=api_prefix)
    application.include_router(admin.router, prefix=api_prefix)

    @application.get("/health", tags=["system"])
    async def health() -> dict[str, str]:
        REQUEST_COUNTER.inc()
        return {"status": "ok", "service": settings.app_name}

    @application.get("/metrics", tags=["system"])
    async def metrics() -> Response:
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return application


app = create_app()
