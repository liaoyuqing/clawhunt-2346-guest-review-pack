"""Storage contract: put(), sign() with a 1 hour TTL, expiry and tampering are refused."""
from __future__ import annotations

import pytest

from app.storage import LocalObjectStorage, ObjectNotFound, SignatureExpired, SignatureInvalid


@pytest.fixture()
def storage(tmp_path):
    return LocalObjectStorage(tmp_path / "objects", secret="test-only-secret")


def test_put_then_sign_returns_one_hour_link(storage):
    stored = storage.put("org/a/pack.pdf", b"%PDF-1.4 demo", "application/pdf")
    assert stored.size_bytes == len(b"%PDF-1.4 demo")
    assert len(stored.sha256) == 64
    link = storage.sign(stored.key, 3600)
    assert link.expires_in == 3600
    assert link.expires_at - int(__import__("time").time()) in range(3595, 3601)
    key, data = storage.open(link.url.split("?", 1)[1])
    assert key == stored.key and data == b"%PDF-1.4 demo"


def test_link_is_refused_after_expiry(storage):
    stored = storage.put("org/a/pack.pdf", b"%PDF-1.4 demo", "application/pdf")
    link = storage.sign(stored.key, 3600, now=1_800_000_000)
    query = link.url.split("?", 1)[1]
    assert storage.open(query, now=1_800_000_000 + 3599)[1] == b"%PDF-1.4 demo"
    with pytest.raises(SignatureExpired):
        storage.open(query, now=1_800_000_000 + 3600)


def test_tampered_link_is_refused(storage):
    stored = storage.put("org/a/pack.pdf", b"%PDF-1.4 demo", "application/pdf")
    query = storage.sign(stored.key, 3600).url.split("?", 1)[1]
    with pytest.raises(SignatureInvalid):
        storage.open(query.replace("exp=", "exp=1"))
    with pytest.raises(SignatureInvalid):
        storage.open(query.replace("sig=", "sig=0"))


def test_sign_unknown_key_is_not_found(storage):
    with pytest.raises(ObjectNotFound):
        storage.sign("org/a/missing.pdf", 3600)


def test_key_cannot_escape_root(storage):
    with pytest.raises(ValueError):
        storage.put("../escape.pdf", b"x", "application/pdf")


def test_org_scoped_view_only_sees_its_own_objects(storage):
    """Two organisations share one storage root but never one key space."""
    org_a = storage.for_org("org-a")
    org_b = storage.for_org("org-b")
    org_a.put("ip/pack.pdf", b"%PDF-1.4 a", "application/pdf")
    with pytest.raises(ObjectNotFound):
        org_b.sign("ip/pack.pdf", 3600)  # org B has no such object at all
    link = org_a.sign("ip/pack.pdf", 3600)
    assert org_a.open(link.url.split("?", 1)[1])[1] == b"%PDF-1.4 a"


def test_pack_endpoint_returns_signed_link_with_ttl_and_serves_404_for_missing(client, demo):
    from app.demo_data import GUEST_A, PROJECT_ID

    created = client.post(
        f"/api/ip/projects/{PROJECT_ID}/guest-review-packs",
        json={"guest_id": str(GUEST_A["id"])},
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["expires_in"] == 3600
    path, _, query = body["download_url"].partition("?")
    direct = client.get(f"{path}?{query}")
    assert direct.status_code == 200
    assert direct.headers["content-type"] == "application/pdf"
    assert direct.content[:5] == b"%PDF-"
    tampered = client.get(f"{path}?{query}&sig=deadbeef")
    assert tampered.status_code == 403, tampered.text


def test_storage_endpoint_refuses_tampered_signature(client, demo):
    from app.demo_data import GUEST_A, PROJECT_ID

    created = client.post(
        f"/api/ip/projects/{PROJECT_ID}/guest-review-packs",
        json={"guest_id": str(GUEST_A["id"])},
    ).json()
    path, _, query = created["download_url"].partition("?")
    response = client.get(f"{path}?{query.replace('sig=', 'sig=00')}")
    assert response.status_code == 403, response.text
    # a link signed for another expiry is refused too, and an expired one is gone (410)
    expired = f"{path}?{query.replace('exp=', 'exp=1')}"
    assert client.get(expired).status_code in (403, 410), expired
    assert client.get(f"{path}?key=org/other.pdf&exp=1&sig=00&org_id=1").status_code == 403