"""One deterministic clock for everything that ends up in a generated PDF.

A pack prints a UTC generated-at stamp in its header, so byte-for-byte reproducible output
needs a way to freeze that stamp. Two switches are supported and neither is needed in
production:

  * PACK_FIXED_NOW=2026-12-07T17:08:00+00:00  freezes utcnow() for the whole process;
  * fixed_clock(instant)                       freezes it for the duration of a block.

Without either, utcnow() returns the real clock and the service behaves normally.
"""
from __future__ import annotations

import os
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterator

FIXED_NOW_ENV = "PACK_FIXED_NOW"
_override: datetime | None = None


def _as_utc(value: datetime | str) -> datetime:
    if isinstance(value, str):
        text = value.strip().replace("Z", "+00:00")
        value = datetime.fromisoformat(text)
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


@contextmanager
def fixed_clock(value: datetime | str) -> Iterator[datetime]:
    """Freeze utcnow() inside the block; nested blocks restore the previous override."""
    global _override
    previous = _override
    _override = _as_utc(value)
    try:
        yield _override
    finally:
        _override = previous


def utcnow() -> datetime:
    """Pinned instant from fixed_clock() / PACK_FIXED_NOW, else the real UTC clock."""
    if _override is not None:
        return _override
    raw = os.environ.get(FIXED_NOW_ENV, "").strip()
    return _as_utc(raw) if raw else datetime.now(timezone.utc)
