"""AC2 + AC3: result registration and the guest_confirmed gate.

* changes_requested  -> each named output goes back to draft, version + 1, rework note attached;
* rejected           -> recorded only; the ticket asks no status/version change for it;
* guest_confirmed    -> true only when EVERY active guest of the project is confirmed; with two
                        guests, one confirmation keeps it false (dedicated test below).
"""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app.demo_data import GUEST_A, GUEST_B, PROJECT_ID
from app.models.ip import GuestConfirmation, IpOutput


def _params(body: dict) -> dict:
    from urllib.parse import parse_qsl

    return dict(parse_qsl(body["download_url"].partition("?")[2]))


def _pdf_text(data: bytes) -> str:
    import io

    from pypdf import PdfReader

    return "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages)


def _confirm(client, guest, result, items, note="", evidence_key=None):
    payload = {
        "guest_id": str(guest["id"]),
        "guest_display_name": guest["display_name"],
        "result": result,
        "confirmed_items": items,
        "note": note,
    }
    if evidence_key is not None:
        payload["evidence_key"] = evidence_key
    response = client.post(
        f"/api/ip/projects/{PROJECT_ID}/guest-confirmations",
        json=payload,
    )
    assert response.status_code == 201, response.text
    return response.json()


def _state(client):
    response = client.get(f"/api/ip/projects/{PROJECT_ID}/guest-review-state")
    assert response.status_code == 200, response.text
    return response.json()


def _rows(client, guest_code: str) -> dict[str, dict]:
    engine_rows = _state(client)["outputs"]
    return {row["title"]: row for row in engine_rows if row["guest_code"] == guest_code}


def test_single_guest_confirmed_keeps_flag_false(client, demo):
    """AC3: two guests, only guest A confirmed -> no output may be flagged guest_confirmed."""
    body = _confirm(client, GUEST_A, "confirmed", ["program_intro", "chapter_timeline"])
    assert body["confirmed_guests"] == 1
    assert body["project_guests"] == 2
    assert body["all_guests_confirmed"] is False
    assert body["guest_confirmed_output_ids"] == []

    state = _state(client)
    assert state["all_guests_confirmed"] is False
    assert [g["latest_result"] for g in state["guests"]] == ["confirmed", None]
    assert all(row["guest_confirmed"] is False for row in state["outputs"])
    # and the database agrees, row by row
    session = client.app_state.session_factory()
    try:
        flags = session.scalars(select(IpOutput.guest_confirmed)).all()
    finally:
        session.close()
    assert list(flags) and not any(flags)


def test_all_guests_confirmed_flips_flag_true(client, demo):
    first = _confirm(client, GUEST_A, "confirmed", ["program_intro"])
    assert first["all_guests_confirmed"] is False
    second = _confirm(client, GUEST_B, "confirmed", ["program_intro"])
    assert second["confirmed_guests"] == 2
    assert second["all_guests_confirmed"] is True

    state = _state(client)
    assert state["all_guests_confirmed"] is True
    approved_g = {
        row["output_id"]
        for row in state["outputs"]
        if row["review_status"] == "approved"
    }
    flagged = {row["output_id"] for row in state["outputs"] if row["guest_confirmed"]}
    assert flagged == approved_g  # exactly the approved rows are flagged
    assert len(flagged) == 5  # guest A: 4 approved rows, guest B: 1


def test_changes_requested_moves_named_outputs_back_to_draft(client, demo):
    """AC2: requested changes revert the named rows, bump versions and keep the note."""
    before = _rows(client, "G1")["入选金句"]
    assert before["review_status"] == "approved"

    body = _confirm(client, GUEST_A, "changes_requested", ["selected_quotations"], note="第二句出处写成 21:45，请核对为 21:40")
    assert body["reverted_output_ids"] == [before["output_id"]]
    assert body["all_guests_confirmed"] is False

    after = _rows(client, "G1")["入选金句"]
    assert after["review_status"] == "draft"
    assert after["version"] == before["version"] + 1
    assert after["guest_confirmed"] is False
    # untouched rows of the same guest stay approved
    assert _rows(client, "G1")["节目介绍"]["review_status"] == "approved"

    session = client.app_state.session_factory()
    try:
        row = session.get(IpOutput, uuid.UUID(before["output_id"]))
        assert row.body["rework_note"] == "第二句出处写成 21:45，请核对为 21:40"
    finally:
        session.close()

    # the next pack for this guest no longer contains the reverted quotation
    pack = client.post(
        f"/api/ip/projects/{PROJECT_ID}/guest-review-packs",
        json={"guest_id": str(GUEST_A["id"])},
    )
    assert pack.status_code == 201, pack.text
    assert before["output_id"] not in pack.json()["output_ids"]
    # ... and the text that was sent back for rework is really gone from the PDF text layer
    ruf = client.get(pack.json()["download_url"].split("?", 1)[0], params=_params(pack.json()))
    assert ruf.status_code == 200
    text = _pdf_text(ruf.content)
    assert "会员不是收租的对象" not in text  # the whole reverted row is gone
    assert "三、入选金句" not in text or "本次无该项目产出" in text
    # the remaining approved rows are still rendered
    for kept in ("四、切片字幕文本", "第一次对接会来了四十个人", GUEST_A["display_name"]):
        assert kept in text, kept


def test_rejected_is_recorded_without_touching_outputs(client, demo):
    """The ticket asks no rework for rejected: record it, leave review_status/version alone."""
    before = _rows(client, "G1")
    body = _confirm(client, GUEST_A, "rejected", [], note="整份素材需要重新审")
    assert body["reverted_output_ids"] == []
    after = _rows(client, "G1")
    assert {t: (r["review_status"], r["version"]) for t, r in after.items()} == {
        t: (r["review_status"], r["version"]) for t, r in before.items()
    }
    assert all(row["review_status"] == "approved" for row in after.values())
    assert [g["latest_result"] for g in _state(client)["guests"]] == ["rejected", None]
    assert _rows(client, "G2")["节目介绍"]["review_status"] == "approved"  # other guest untouched


def test_changes_requested_on_every_item_reverts_whole_pack(client, demo):
    items = ["program_intro", "chapter_timeline", "selected_quotations", "clip_subtitles"]
    body = _confirm(client, GUEST_A, "changes_requested", items, note="整份重做")
    assert len(body["reverted_output_ids"]) == 4
    assert all(row["review_status"] == "draft" for row in _rows(client, "G1").values())
    response = client.post(
        f"/api/ip/projects/{PROJECT_ID}/guest-review-packs",
        json={"guest_id": str(GUEST_A["id"])},
    )
    assert response.status_code == 409  # nothing approved left to publish


def test_confirm_then_change_request_after_all_confirmed_clears_flags(client, demo):
    _confirm(client, GUEST_A, "confirmed", ["program_intro"])
    _confirm(client, GUEST_B, "confirmed", ["program_intro"])
    assert _state(client)["all_guests_confirmed"] is True
    _confirm(client, GUEST_A, "changes_requested", ["selected_quotations"], note="第三句要删")
    state = _state(client)
    assert state["all_guests_confirmed"] is False
    assert all(row["guest_confirmed"] is False for row in state["outputs"])


def test_confirmation_rejects_item_of_another_guest(client, demo):
    guest_b_row = _rows(client, "G2")["节目介绍"]["output_id"]
    response = client.post(
        f"/api/ip/projects/{PROJECT_ID}/guest-confirmations",
        json={
            "guest_id": str(GUEST_A["id"]),
            "guest_display_name": GUEST_A["display_name"],
            "result": "confirmed",
            "confirmed_items": [guest_b_row],
        },
    )
    assert response.status_code == 422, response.text


def test_confirmation_requires_matching_guest_name(client, demo):
    response = client.post(
        f"/api/ip/projects/{PROJECT_ID}/guest-confirmations",
        json={
            "guest_id": str(GUEST_A["id"]),
            "guest_display_name": "别人",
            "result": "confirmed",
            "confirmed_items": ["program_intro"],
        },
    )
    assert response.status_code == 422, response.text


def test_confirmation_without_items_is_rejected(client, demo):
    response = client.post(
        f"/api/ip/projects/{PROJECT_ID}/guest-confirmations",
        json={
            "guest_id": str(GUEST_A["id"]),
            "guest_display_name": GUEST_A["display_name"],
            "result": "confirmed",
            "confirmed_items": [],
        },
    )
    assert response.status_code == 422, response.text


@pytest.mark.parametrize(
    "bad_key",
    [
        "/etc/passwd",
        "../secret.pdf",
        "evidence/../../secret.pdf",
        "foo/../secret",
        "a/./b",
        "x/../../y",
        "C:/Windows/win.ini",
        "https://example.com/ev.png",
        "evidence/2026#1.png",
        " evidence.png",
        "evidence.png ",
    ],
)
def test_confirmation_rejects_unsafe_evidence_key(client, demo, bad_key):
    """evidence_key is a stored reference, never a path: absolute and traversal keys are 422."""
    response = client.post(
        f"/api/ip/projects/{PROJECT_ID}/guest-confirmations",
        json={
            "guest_id": str(GUEST_A["id"]),
            "guest_display_name": GUEST_A["display_name"],
            "result": "confirmed",
            "confirmed_items": ["program_intro"],
            "evidence_key": bad_key,
        },
    )
    assert response.status_code == 422, response.text


def test_confirmation_accepts_relative_evidence_key(client, demo):
    key = "evidence/2026-12-07/guest-a.png"
    body = _confirm(
        client, GUEST_A, "confirmed", ["program_intro"], evidence_key=key
    )
    assert body["confirmed_guests"] == 1
    session = client.app_state.session_factory()
    try:
        stored = session.scalars(select(GuestConfirmation.evidence_key)).all()
    finally:
        session.close()
    assert key in stored
