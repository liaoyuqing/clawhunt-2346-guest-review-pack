"""AC1: the review pack PDF carries exactly the approved outputs of ONE guest.

Assertions are made on the PDF text layer (pypdf), never on "a file exists".
"""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone

import pytest

from app.demo_data import (
    CREATOR_ID,
    GUEST_A,
    GUEST_B,
    GUEST_B_ONLY,
    ORG_ID,
    PROJECT_ID,
    PROJECT_TITLE,
    SITE_ID,
    THIRD_PARTY,
    UNAPPROVED,
)
from app.models.ip import IpGuest, IpOutput

# text that only exists in rows which must NOT reach guest A's pack:
#   GUEST_B_ONLY  - approved text of the other guest of the same project
#   UNAPPROVED    - guest B's pending_guest quotation and draft subtitles
#   THIRD_PARTY   - free text of a third party that is never an ip_outputs row at all
NOT_IN_GUEST_A_PACK = (
    GUEST_B_ONLY,
    UNAPPROVED,
    THIRD_PARTY,
    "供应链服务商看懂会员空间",
    "稳定的月度订单池",
    "没有订单池",
    "私下转述的第三方评价",
    "某位不愿具名的会员老板",
)


class _FixedClock(datetime):
    """Pin the generated-at minute: the PDF prints it, so two API builds are byte-identical
    only when both see the same minute."""

    @classmethod
    def now(cls, tz=None):
        pinned = datetime(2026, 12, 7, 17, 8, tzinfo=timezone.utc)
        return pinned.astimezone(tz) if tz is not None else pinned


def _pack(client, guest_id=GUEST_A["id"], project_id=PROJECT_ID):
    response = client.post(
        f"/api/ip/projects/{project_id}/guest-review-packs",
        json={"guest_id": str(guest_id)},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _text(client, download_url: str) -> str:
    path, _, query = download_url.partition("?")
    response = client.get(f"{path}?{query}")
    assert response.status_code == 200, response.text
    assert response.url.path
    return _pdf_text(response.content)


def _params(body: dict) -> dict:
    from urllib.parse import parse_qsl

    return dict(parse_qsl(body["download_url"].partition("?")[2]))


def _pdf_text(data: bytes) -> str:
    import io

    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def test_pack_contains_every_approved_output(client, demo):
    body = _pack(client)
    text = _text(client, body["download_url"])
    for needle in (
        PROJECT_TITLE,
        GUEST_A["display_name"],
        "会员不是收租的对象，是可以互相介绍生意的邻居。",
        "06:20 第一段",
        "我们先把 100 家会员按订单频次分成三档。",
        "第一次对接会来了四十个人，成交为零。",
        "38:10",
        "58 分钟",
    ):
        assert needle in text, needle
    # every section label of the template is present
    for label in ("待嘉宾确认稿", "生成时间", "一、节目介绍", "二、章节时间轴", "三、入选金句", "四、切片字幕文本"):
        assert label in text, label
    # header carries the generation instant in UTC
    assert re.search(r"生成时间\s*\d{4}-\d{2}-\d{2} \d{2}:\d{2} UTC", text), text[:200]


def test_pack_excludes_other_guest_and_unapproved_outputs(client, demo):
    body = _pack(client)
    text = _text(client, body["download_url"])
    for needle in NOT_IN_GUEST_A_PACK:
        assert needle not in text, f"leaked into guest A pack: {needle}"  # exclusion set
    assert GUEST_B["display_name"] not in text
    # the row list returned by the API is exactly guest A's approved rows
    assert len(body["output_ids"]) == 4


def test_pack_of_guest_b_contains_only_guest_b(client, demo):
    body = _pack(client, GUEST_B["id"])
    text = _text(client, body["download_url"])
    assert GUEST_B_ONLY in text
    assert "会员不是收租的对象，是可以互相介绍生意的邻居。" not in text
    assert GUEST_A["display_name"] not in text
    assert len(body["output_ids"]) == 1  # guest B has exactly one approved row


def test_pack_rejects_guest_without_approved_outputs(client, demo):
    """A guest whose only rows are draft/pending_guest gets 409 - nothing is rendered from them."""
    session = client.app_state.session_factory()
    try:
        extra = uuid.uuid4()
        session.add(
            IpGuest(
                id=extra,
                org_id=ORG_ID,
                site_id=SITE_ID,
                created_by=CREATOR_ID,
                project_id=PROJECT_ID,
                guest_code="G9",
                guest_display_name="未录制嘉宾",
                sort_order=9,
            )
        )
        session.add(
            IpOutput(
                org_id=ORG_ID,
                site_id=SITE_ID,
                created_by=CREATOR_ID,
                project_id=PROJECT_ID,
                guest_code="G9",
                kind="program_intro",
                title="节目介绍",
                body={"summary": UNAPPROVED},
                review_status="pending_guest",
                guest_confirmed=False,
                version=1,
            )
        )
        session.commit()
    finally:
        session.close()
    response = client.post(
        f"/api/ip/projects/{PROJECT_ID}/guest-review-packs",
        json={"guest_id": str(extra)},
    )
    assert response.status_code == 409, response.text
    assert "approved" in response.json()["detail"]


def test_pack_unknown_guest_is_404(client, demo):
    response = client.post(
        f"/api/ip/projects/{PROJECT_ID}/guest-review-packs",
        json={"guest_id": str(uuid.uuid4())},
    )
    assert response.status_code == 404, response.text


@pytest.mark.parametrize("round_no", [1, 2])
def test_pack_layout_is_stable_for_same_input(client, demo, monkeypatch, round_no):
    """Two independent pack builds from the same approved rows give the same bytes and digest."""
    monkeypatch.setattr("app.services.review_pack.datetime", _FixedClock)
    first = _pack(client)
    second = _pack(client)
    assert second["sha256"] == first["sha256"], (first["sha256"], second["sha256"])
    assert second["size_bytes"] == first["size_bytes"]
    assert sorted(second["output_ids"]) == sorted(first["output_ids"])
    a = client.get(first["download_url"].split("?", 1)[0], params=_params(first))
    b = client.get(second["download_url"].split("?", 1)[0], params=_params(second))
    assert a.status_code == b.status_code == 200
    assert a.content == b.content
    assert a.headers["content-type"] == "application/pdf"
