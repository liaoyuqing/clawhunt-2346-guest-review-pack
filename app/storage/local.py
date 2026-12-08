"""Local-filesystem storage stub implementing the ObjectStorage contract.

Real deployment: replace put()/sign() with the cloud object store SDK wrapper
(put object + generate a pre-signed GET URL with 1h TTL). Everything above this
module (services, API, tests) only depends on ObjectStorage.put/sign/open.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from pathlib import Path
from urllib.parse import parse_qsl, quote, urlencode

from app.storage.base import (
    ObjectNotFound,
    ObjectStorage,
    SignatureExpired,
    SignatureInvalid,
    SignedURL,
    StoredObject,
)


class LocalObjectStorage(ObjectStorage):
    """Files under root/<key>; links are HMAC-signed tokens served by /api/storage/download."""

    def __init__(self, root: str | Path, link_path: str = "/api/storage/download", secret: str | None = None):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.link_path = link_path
        # A per-process random secret is enough for the stub; a real backend never needs it.
        self._secret = (secret or secrets.token_hex(32)).encode()
        self._scope = ""  # set by for_org(); the bare storage reaches every org

    def for_org(self, org_id) -> "LocalObjectStorage":
        view = LocalObjectStorage.__new__(LocalObjectStorage)
        view.root = self.root
        view.link_path = self.link_path
        view._secret = self._secret
        view._scope = f"org/{org_id}"
        view.root.mkdir(parents=True, exist_ok=True)
        return view

    def _path(self, key: str) -> Path:
        if not key or key.startswith("/") or ".." in Path(key).parts:
            raise ValueError("invalid object key")
        scoped = f"{self._scope}/{key}" if self._scope else key
        path = (self.root / scoped).resolve()
        if self.root.resolve() not in path.parents:
            raise ValueError("object key escapes storage root")
        return path

    def put(self, key: str, data: bytes, content_type: str) -> StoredObject:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return StoredObject(
            key=key,
            size_bytes=len(data),
            sha256=hashlib.sha256(data).hexdigest(),
            content_type=content_type,
        )

    def _signature(self, key: str, exp: int) -> str:
        msg = f"{key}|{exp}".encode()
        return hmac.new(self._secret, msg, hashlib.sha256).hexdigest()

    def sign(self, key: str, ttl_seconds: int, now: int | None = None) -> SignedURL:
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive")
        if not self._path(key).exists():
            raise ObjectNotFound(key)
        now_i = int(time.time() if now is None else now)
        exp = now_i + int(ttl_seconds)
        query = urlencode({"key": key, "exp": exp, "sig": self._signature(key, exp)}, quote_via=quote)
        return SignedURL(
            url=f"{self.link_path}?{query}",
            expires_in=int(ttl_seconds),
            expires_at=exp,
            key=key,
        )

    def open(self, token: str, now: int | None = None) -> tuple[str, bytes]:
        """token: the query part of the signed link ("key=..&exp=..&sig=..")."""
        params = dict(parse_qsl(token, keep_blank_values=True))
        key = params.get("key", "")
        try:
            exp = int(params.get("exp", "0"))
        except ValueError as exc:
            raise SignatureInvalid("exp is not an integer") from exc
        sig = params.get("sig", "")
        expected = self._signature(key, exp)
        if not hmac.compare_digest(expected, sig):
            raise SignatureInvalid("signature mismatch")
        now_i = int(time.time() if now is None else now)
        if now_i >= exp:
            raise SignatureExpired(f"link expired at {exp}")
        path = self._path(key)
        if not path.exists():
            raise ObjectNotFound(key)
        return key, path.read_bytes()
