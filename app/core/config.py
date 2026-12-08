"""Runtime configuration. Everything is read from environment variables only."""
from __future__ import annotations

import os
from dataclasses import dataclass


def _env(name: str, default: str | None = None, *, required: bool = False) -> str:
    value = os.environ.get(name, default)
    if required and not value:
        raise RuntimeError(f"environment variable {name} is required")
    return value or ""


@dataclass(frozen=True)
class Settings:
    database_url: str
    app_org_id: str
    app_site_id: str
    app_created_by: str
    storage_backend: str
    storage_local_root: str
    storage_public_base_url: str
    signed_url_ttl_seconds: int

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            database_url=_env("DATABASE_URL", required=True),
            app_org_id=_env("APP_ORG_ID", "00000000-0000-0000-0000-00000000a001"),
            app_site_id=_env("APP_SITE_ID", "00000000-0000-0000-0000-00000000a002"),
            app_created_by=_env("APP_CREATED_BY", "00000000-0000-0000-0000-00000000a003"),
            storage_backend=_env("STORAGE_BACKEND", "local"),
            storage_local_root=_env("STORAGE_LOCAL_ROOT", "./var/storage"),
            storage_public_base_url=_env("STORAGE_PUBLIC_BASE_URL", ""),
            signed_url_ttl_seconds=int(_env("SIGNED_URL_TTL_SECONDS", "3600")),
        )


def get_settings() -> "Settings":
    return Settings.from_env()
