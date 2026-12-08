"""FastAPI application factory. All wiring comes from environment configuration."""
from __future__ import annotations

import logging
import os

from fastapi import FastAPI

from app.api import routes_guest_review, routes_health, routes_storage
from app.core.config import Settings
from app.db import build_engine, build_session_factory
from app.storage import LocalObjectStorage


def create_app(settings: Settings | None = None, storage=None) -> FastAPI:
    settings = settings or Settings.from_env()
    logging.basicConfig(level=logging.INFO)
    app = FastAPI(
        title="Personal IP content assistant - guest confirmation",
        version="1.0.0",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )
    app.state.settings = settings
    app.state.engine = build_engine(settings)
    app.state.session_factory = build_session_factory(app.state.engine)
    link_path = "/api/storage/download"
    if settings.storage_public_base_url:
        link_path = settings.storage_public_base_url.rstrip("/") + "/api/storage/download"
    app.state.storage = storage or LocalObjectStorage(
        settings.storage_local_root,
        link_path=link_path,
    )
    app.include_router(routes_health.router, prefix="/api")
    app.include_router(routes_storage.router, prefix="/api")
    app.include_router(routes_guest_review.router, prefix="/api/ip")
    return app


# ASGI entry point for `uvicorn app.main:app`; DATABASE_URL must be set in the environment.
# Built lazily so that importing this module for tests does not open a database connection.
app = create_app() if os.environ.get("DATABASE_URL") else None
