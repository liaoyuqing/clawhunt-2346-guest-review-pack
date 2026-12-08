"""Build a complete, self-contained application runtime (migrate, seed, serve).

Used by scripts/run_code_acceptance.py so that the acceptance run needs nothing but
TEST_DATABASE_URL: the schema is migrated to head, the fictional demo rows are reset, and a
TestClient talks to the real ASGI app with a scratch object-storage root.
"""
from __future__ import annotations

import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

ROOT = Path(__file__).resolve().parent.parent
TABLES = (
    "guest_confirmations",
    "guest_review_packs",
    "ip_outputs",
    "ip_guests",
    "ip_projects",
    "alembic_version",
)


class Application:
    def __init__(self, app, url: str, storage_root: Path):
        self.app = app
        self.url = url
        self.storage_root = storage_root

    @property
    def session_factory(self):
        return self.app.state.session_factory

    @contextmanager
    def session(self):
        s = self.session_factory()
        try:
            yield s
            s.commit()
        finally:
            s.close()

    @property
    def client(self) -> TestClient:
        return self._client

    def reset(self) -> dict:
        from app.cli import seed

        with self.session() as s:
            return seed(s, reset=True)

    def grep_audit(self) -> dict:
        """Static audit: no mail/sms/HTTP client import and no send-style call site in app/."""
        from scripts.audit_outbound import audit

        return audit(ROOT / "app")


@contextmanager
def build_application(url: str | None = None, storage_root: str | Path | None = None):
    url = url or os.environ.get("TEST_DATABASE_URL", "").strip()
    if not url:
        raise SystemExit("TEST_DATABASE_URL is required (PostgreSQL 16); there is no fallback")
    # alembic/env.py reads DATABASE_URL: point the migration at the test database for this run
    os.environ["DATABASE_URL"] = url
    from app.demo_data import CREATOR_ID, ORG_ID, SITE_ID
    from app.main import create_app

    engine = create_engine(url, future=True)
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    if _has_version(engine):
        command.downgrade(cfg, "base")  # start from an empty schema every run
    command.upgrade(cfg, "head")
    engine.dispose()

    from app.core.config import Settings

    root = Path(storage_root or tempfile.mkdtemp(prefix="ip027-storage-"))
    settings = Settings(
        database_url=url,
        app_org_id=str(ORG_ID),
        app_site_id=str(SITE_ID),
        app_created_by=str(CREATOR_ID),
        storage_backend="local",
        storage_local_root=str(root),
        storage_public_base_url="",
        signed_url_ttl_seconds=3600,
    )
    app = create_app(settings)
    with TestClient(app) as test_client:
        runtime = Application(app, url, root)
        runtime._client = test_client
        runtime.reset()
        yield runtime


def _has_version(engine) -> bool:
    from sqlalchemy import inspect

    return "ip_projects" in inspect(engine).get_table_names()
