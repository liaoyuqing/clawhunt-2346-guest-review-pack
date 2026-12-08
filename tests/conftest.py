"""Test fixtures. The suite runs ONLY against PostgreSQL 16 given by TEST_DATABASE_URL.

There is deliberately no SQLite fallback: the schema uses JSONB, partial unique indexes and
timestamptz, and a green run on another engine would say nothing about the recorded behaviour.
Without the variable every test in this package is skipped with the reason printed.
"""
from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

DB_URL = os.environ.get("TEST_DATABASE_URL", "").strip()
if not DB_URL:
    pytest.skip(
        "TEST_DATABASE_URL is not set: the suite needs a PostgreSQL 16 database "
        "(e.g. TEST_DATABASE_URL=postgresql+psycopg://<user>:<password>@<host>:<port>/<db>); "
        "there is no SQLite fallback on purpose",
        allow_module_level=True,
    )

os.environ["DATABASE_URL"] = DB_URL

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.demo_data import CREATOR_ID, ORG_ID, SITE_ID  # noqa: E402

TABLES = ("guest_confirmations", "guest_review_packs", "ip_outputs", "ip_guests", "ip_projects", "alembic_version")


@pytest.fixture(scope="session")
def schema() -> str:
    """Drop the ticket tables, migrate to head once, hand back the URL."""
    engine = create_engine(DB_URL, future=True)
    with engine.begin() as conn:
        for table in TABLES:
            conn.execute(text(f'DROP TABLE IF EXISTS "{table}" CASCADE'))
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    command.upgrade(cfg, "head")
    yield DB_URL
    with engine.begin() as conn:
        for table in TABLES:
            conn.execute(text(f'DROP TABLE IF EXISTS "{table}" CASCADE'))
    engine.dispose()


@pytest.fixture()
def db(schema):
    engine = create_engine(schema, future=True)
    factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    session = factory()
    try:
        yield session
        session.rollback()
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client(schema, tmp_path):
    """App wired to the test database and to a scratch storage root."""
    from app.core.config import Settings
    from app.main import create_app

    settings = Settings(
        database_url=schema,
        app_org_id=str(ORG_ID),
        app_site_id=str(SITE_ID),
        app_created_by=str(CREATOR_ID),
        storage_backend="local",
        storage_local_root=str(tmp_path / "storage"),
        storage_public_base_url="",
        signed_url_ttl_seconds=3600,
    )
    app = create_app(settings)
    with TestClient(app) as test_client:
        test_client.app_state = app.state
        yield test_client


@pytest.fixture()
def demo(client):
    """Seed the fictional demo project through the same code path the CLI uses."""
    from app.cli import seed

    session = client.app_state.session_factory()
    try:
        result = seed(session, reset=True)
        session.commit()
    finally:
        session.close()
    return result