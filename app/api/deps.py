"""FastAPI dependencies: DB session per request, tenant identity from env-configured defaults.

The tenant guard is minimal on purpose: a real deployment resolves org/site/actor from the
authentication middleware of the platform; here they come from APP_ORG_ID / APP_SITE_ID /
APP_CREATED_BY so every row still carries org_id, site_id and created_by."""
from __future__ import annotations

import uuid
from collections.abc import Iterator

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.config import Settings


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_session(request: Request) -> Iterator[Session]:
    factory = request.app.state.session_factory
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_storage(request: Request):
    """Storage is bound to the caller's org, so a link issued to org A never serves org B."""
    org_id = uuid.UUID(request.app.state.settings.app_org_id)
    return request.app.state.storage.for_org(org_id)


class Identity:
    __slots__ = ("org_id", "site_id", "created_by")

    def __init__(self, org_id: uuid.UUID, site_id: uuid.UUID, created_by: uuid.UUID):
        self.org_id = org_id
        self.site_id = site_id
        self.created_by = created_by


def get_identity(settings: Settings = Depends(get_settings)) -> Identity:
    return Identity(
        org_id=uuid.UUID(settings.app_org_id),
        site_id=uuid.UUID(settings.app_site_id),
        created_by=uuid.UUID(settings.app_created_by),
    )

