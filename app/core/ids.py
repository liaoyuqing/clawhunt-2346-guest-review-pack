"""Deterministic identifiers so the same logical entity keeps the same UUID across runs."""
from __future__ import annotations

import uuid

UUID_NAMESPACE = uuid.UUID("6f0c4a8e-7d1b-4a52-9a63-5c2f0b9d31aa")


def stable_uuid(*parts: str) -> uuid.UUID:
    return uuid.uuid5(UUID_NAMESPACE, "|".join(parts))
