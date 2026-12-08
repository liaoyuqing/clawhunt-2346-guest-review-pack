"""Acceptance run: drive the two endpoints through the real ASGI app on PostgreSQL 16 and
write machine-readable evidence to docs/checks/.

Usage (TEST_DATABASE_URL must be set):
  python scripts/run_code_acceptance.py --out docs/checks

Every line uses the fixed fields "AC= CHECK= EXPECTED= ACTUAL= 结果=".
Exit code is 0 only when every check passed.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import os
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pypdf import PdfReader  # noqa: E402

from app.application import build_application  # noqa: E402
from app.demo_data import (  # noqa: E402
    GUEST_A,
    GUEST_B,
    GUEST_B_ONLY,
    PROJECT_ID,
    THIRD_PARTY,
    UNAPPROVED,
)
from app.models.ip import IpOutput  # noqa: E402
from app.services import clock  # noqa: E402

LINES: list[str] = []
FAILED = 0


PINNED_NOW = "2026-12-07T17:08:00+00:00"  # the instant of the committed evidence


def check(ac: str, name: str, expected, actual) -> None:
    global FAILED
    ok = expected == actual
    if not ok:
        FAILED += 1
    verdict = "PASS" if ok else "FAIL"
    LINES.append(f"AC={ac} CHECK={name} EXPECTED={expected} ACTUAL={actual} 结果={verdict}")


def text_of(data: bytes) -> str:
    return "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages)


# The ticket names four content classes for the pack. Every approved row of a kind renders the
# section of that class, so each class gets its own section assertion and its own item
# assertion: a class that stopped rendering turns exactly one of them red instead of silently
# shrinking the document.
SECTION_HEADINGS = {
    "program_intro": "一、节目介绍",
    "chapter_timeline": "二、章节时间轴",
    "selected_quotations": "三、入选金句",
    "clip_subtitles": "四、切片字幕文本",
}
SECTION_ITEMS = {
    "program_intro": "主创： 主持人 陈默",
    "chapter_timeline": "06:20 第一段：100 家会员的分层方法",
    "selected_quotations": "· 会员不是收租的对象，是可以互相介绍生意的邻居。",
    "clip_subtitles": "切片 2： 对接会复盘",
}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="docs/checks")
    ap.add_argument("--log", default="", help="also write the PASS/FAIL lines here as UTF-8")
    args = ap.parse_args(argv)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    os.environ[clock.FIXED_NOW_ENV] = PINNED_NOW  # deterministic generated-at (see app/services/clock.py)

    with build_application() as api:
        c = api.client
        base = f"/api/ip/projects/{PROJECT_ID}"

        # ---------- AC1: pack built only from the approved outputs of ONE guest
        r = c.post(f"{base}/guest-review-packs", json={"guest_id": str(GUEST_A["id"])})
        check("AC1", "pack_endpoint_http_status", 201, r.status_code)
        pack = r.json()
        check("AC1", "signed_link_expires_in_seconds", 3600, pack["expires_in"])
        pdf = c.get(pack["download_url"])
        check("AC1", "download_http_status", 200, pdf.status_code)
        check("AC1", "download_content_type", "application/pdf", pdf.headers["content-type"])
        (out / "guest-a-pack.pdf").write_bytes(pdf.content)
        reader = PdfReader(io.BytesIO(pdf.content))
        check("AC1", "pdf_page_count", 1, len(reader.pages))
        text = text_of(pdf.content)
        (out / "guest-a-pack.txt").write_text(text, encoding="utf-8")
        big = "yes" if len(text) >= 400 else str(len(text))
        check("AC1", "pdf_text_layer_extracted", "yes", big)
        for needle in (
            "待嘉宾确认稿",
            "生成时间",
            "嘉宾确认包",
            "一、节目介绍",
            "二、章节时间轴",
            "三、入选金句",
            "四、切片字幕文本",
            "会员不是收租的对象",
            "第一次对接会来了四十个人",
            GUEST_A["display_name"],
        ):
            check("AC1", f"pdf_text_contains::{needle}", True, needle in text)
        check("AC1", "header_mark_present_on_every_page", len(reader.pages), text.count("待嘉宾确认稿"))
        # one section assertion per content class named by the ticket
        for kind, heading in SECTION_HEADINGS.items():
            check("AC1", f"pdf_text_contains_section::{kind}", True, heading in text)
        # and one item assertion per class, so the section really carries its payload
        for kind, item in SECTION_ITEMS.items():
            check("AC1", f"pdf_text_contains_item::{kind}", True, item in text)
        for needle in (GUEST_B["display_name"], GUEST_B_ONLY, UNAPPROVED, THIRD_PARTY):
            check("AC1", f"pdf_text_excludes::{needle}", False, needle in text)

        again = c.post(f"{base}/guest-review-packs", json={"guest_id": str(GUEST_A["id"])}).json()
        second = c.get(again["download_url"]).content
        check("AC1", "same_input_same_sha256", pack["sha256"], hashlib.sha256(second).hexdigest())
        check("AC1", "same_input_same_bytes", True, second == pdf.content)

        # ---------- AC2: changes_requested moves the named outputs back to draft
        def state() -> dict:
            return c.get(f"{base}/guest-review-state").json()

        rows = {o["kind"]: o for o in state()["outputs"] if o["guest_code"] == "G1"}
        quote_id = rows["selected_quotations"]["output_id"]
        note = "第二句出处请核对为 21:40"
        r = c.post(f"{base}/guest-confirmations", json={
            "guest_id": str(GUEST_A["id"]),
            "guest_display_name": GUEST_A["display_name"],
            "result": "changes_requested",
            "confirmed_items": [quote_id],
            "note": note,
        })
        check("AC2", "confirmation_endpoint_http_status", 201, r.status_code)
        check("AC2", "reverted_output_ids", [quote_id], r.json()["reverted_output_ids"])
        after = {o["output_id"]: o for o in state()["outputs"]}
        check("AC2", "reverted_review_status", "draft", after[quote_id]["review_status"])
        check("AC2", "reverted_version", rows["selected_quotations"]["version"] + 1, after[quote_id]["version"])
        check("AC2", "reverted_guest_confirmed", False, after[quote_id]["guest_confirmed"])
        check("AC2", "unnamed_row_stays_approved", "approved",
              after[rows["program_intro"]["output_id"]]["review_status"])
        with api.session() as s:
            check("AC2", "rework_note_in_body", note, s.get(IpOutput, uuid.UUID(quote_id)).body.get("rework_note"))
        repack = c.post(f"{base}/guest-review-packs", json={"guest_id": str(GUEST_A["id"])}).json()
        check("AC2", "reverted_row_absent_from_next_pack", False, quote_id in repack["output_ids"])
        repack_text = text_of(c.get(repack["download_url"]).content)
        check("AC2", "reverted_text_absent_from_next_pack", False,
              "会员不是收租的对象" in repack_text)
        # a class whose only row went back to draft disappears from the pack, while the other
        # three classes are still rendered: the section set shrinks, the document does not break
        check("AC2", "reverted_class_section_absent", False, SECTION_HEADINGS["selected_quotations"] in repack_text)
        for kind in ("program_intro", "chapter_timeline", "clip_subtitles"):
            check("AC2", f"other_class_section_still_present::{kind}", True,
                  SECTION_HEADINGS[kind] in repack_text)

        # ---------- AC3: one confirmed guest is not enough
        api.reset()
        rows = [o["output_id"] for o in state()["outputs"]
                if o["guest_code"] == "G1" and o["review_status"] == "approved"]
        r = c.post(f"{base}/guest-confirmations", json={
            "guest_id": str(GUEST_A["id"]),
            "guest_display_name": GUEST_A["display_name"],
            "result": "confirmed",
            "confirmed_items": rows,
        }).json()
        check("AC3", "one_of_two_all_guests_confirmed", False, r["all_guests_confirmed"])
        ratio = f"{r['confirmed_guests']}/{r['project_guests']}"
        check("AC3", "one_of_two_confirmed_guests", "1/2", ratio)
        s1 = state()
        check("AC3", "one_of_two_guest_confirmed_flags", 0, sum(1 for o in s1["outputs"] if o["guest_confirmed"]))
        r = c.post(f"{base}/guest-confirmations", json={
            "guest_id": str(GUEST_B["id"]),
            "guest_display_name": GUEST_B["display_name"],
            "result": "confirmed",
            "confirmed_items": ["节目介绍"],
        }).json()
        check("AC3", "two_of_two_all_guests_confirmed", True, r["all_guests_confirmed"])
        s2 = state()
        check("AC3", "flagged_equals_approved_rows",
              sum(1 for o in s2["outputs"] if o["review_status"] == "approved"),
              sum(1 for o in s2["outputs"] if o["guest_confirmed"]))
        check("AC3", "unapproved_rows_flagged", 0,
              sum(1 for o in s2["outputs"] if o["review_status"] != "approved" and o["guest_confirmed"]))

        # ---------- AC4: no outbound channel anywhere in app/
        found = api.grep_audit()
        check("AC4", "mail_sms_http_import_findings", 0, found["imports"])
        check("AC4", "dynamic_import_findings", 0, found["dynamic"])
        check("AC4", "scanner_import_forms", 4,
              found["coverage"]["static_import_forms"] + found["coverage"]["dynamic_import_forms"])
        check("AC4", "sender_call_site_findings", 0, found["calls"])

    log_text = "\n".join(LINES) + "\n"
    (out / "ac-states.log").write_text(log_text, encoding="utf-8")
    if args.log:
        Path(args.log).write_text(log_text + f"TOTAL={len(LINES)} FAILED={FAILED}\n", encoding="utf-8")
    print("\n".join(LINES))
    print(f"TOTAL={len(LINES)} FAILED={FAILED}")
    return 0 if FAILED == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
