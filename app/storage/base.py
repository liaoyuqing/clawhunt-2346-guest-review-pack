"""Object storage interface. Two operations only: put() and sign()."""
from __future__ import annotations

from dataclasses import dataclass


class ObjectNotFound(Exception):
    pass


class SignatureExpired(Exception):
    """Raised when a signed link is presented after its expiry."""


class SignatureInvalid(Exception):
    """Raised when a signed link was tampered with or signed by another secret."""


@dataclass(frozen=True)
class StoredObject:
    key: str
    size_bytes: int
    sha256: str
    content_type: str


@dataclass(frozen=True)
class SignedURL:
    url: str
    expires_in: int
    expires_at: int
    key: str


class ObjectStorage:
    """Storage-agnostic contract. Real backends (OSS/COS/MinIO) implement the same calls."""

    def for_org(self, org_id) -> "ObjectStorage":
        """View of this storage that only reaches objects below org/<org_id>/."""
        raise NotImplementedError

    def put(self, key: str, data: bytes, content_type: str) -> StoredObject:
        raise NotImplementedError

    def sign(self, key: str, ttl_seconds: int, now: int | None = None) -> SignedURL:
        raise NotImplementedError

    def open(self, token: str, now: int | None = None) -> tuple[str, bytes]:
        """Resolve a signed link and return (key, bytes); raises SignatureExpired/SignatureInvalid."""
        raise NotImplementedError
