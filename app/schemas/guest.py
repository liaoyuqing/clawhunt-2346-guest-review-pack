"""Request/response models for the two guest-confirmation endpoints."""
from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

GuestResult = Literal["confirmed", "changes_requested", "rejected"]

# evidence_key is stored as an opaque reference only, but a relative object-key shape keeps a
# client from parking an absolute path or a traversal string in the table for a later reader.
_OBJECT_KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]*$")


class PackRequest(BaseModel):
    guest_id: uuid.UUID


class PackResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    pack_id: uuid.UUID
    project_id: uuid.UUID
    guest_id: uuid.UUID
    page_count: int
    size_bytes: int
    sha256: str
    output_ids: list[str]
    storage_key: str
    generated_at: datetime
    download_url: str
    expires_in: int
    expires_at: datetime


class ConfirmationRequest(BaseModel):
    guest_id: uuid.UUID
    guest_display_name: str = Field(min_length=1, max_length=120)
    result: GuestResult
    confirmed_items: list[str] = Field(default_factory=list)
    evidence_key: str | None = Field(default=None, max_length=400)
    note: str = Field(default="", max_length=4000)

    @field_validator("confirmed_items")
    @classmethod
    def _items(cls, value: list[str]) -> list[str]:
        cleaned = [v.strip() for v in value if v and v.strip()]
        return cleaned

    @field_validator("evidence_key")
    @classmethod
    def _evidence_key(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if value != value.strip():
            raise ValueError("evidence_key must not start or end with whitespace")
        if "\\" in value:
            raise ValueError("evidence_key must use / as the only separator")
        if "://" in value:
            raise ValueError("evidence_key must be an object key, not a URL")
        if any(ch in value for ch in "?#%"):
            raise ValueError("evidence_key must not contain ? # or %")
        if value.startswith("/"):
            raise ValueError("evidence_key must be a relative object key, not an absolute path")
        if len(value) > 1 and value[1] == ":":
            raise ValueError("evidence_key must not look like a Windows drive path")
        if any(part in ("", ".", "..") for part in value.split("/")):
            raise ValueError(
                "evidence_key must not contain empty, . or .. segments after normalization"
            )
        if _OBJECT_KEY.match(value) is None:
            raise ValueError(
                "evidence_key may contain only letters, digits and . _ - : /, and must start "
                "with a letter or digit"
            )
        return value


class ConfirmationResponse(BaseModel):
    confirmation_id: uuid.UUID
    guest_id: uuid.UUID
    guest_display_name: str
    result: GuestResult
    confirmed_items: list[str]
    reverted_output_ids: list[str]
    project_guests: int
    confirmed_guests: int
    all_guests_confirmed: bool
    guest_confirmed_output_ids: list[str] = Field(default_factory=list)


class ProjectStateOutput(BaseModel):
    output_id: uuid.UUID
    guest_code: str
    kind: str
    title: str
    review_status: str
    guest_confirmed: bool
    version: int


class ProjectStateResponse(BaseModel):
    project_id: uuid.UUID
    guests: list[dict]
    outputs: list[ProjectStateOutput]
    all_guests_confirmed: bool
