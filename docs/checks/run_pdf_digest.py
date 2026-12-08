"""Verify the committed pack PDF without a database and without touching the system clock.

Usage (from the repository root):
  python docs/checks/run_pdf_digest.py

It prints the byte size and sha256 of docs/checks/guest-a-pack.pdf and compares them with the
digest recorded for this delivery. Exit code 0 only on a match, so a buyer can check the claimed
number in one command. Regeneration is covered by AC1 (same_input_same_sha256 / same_input_same_bytes)
and by tests/test_guest_review_pack.py; both pin the clock through app/services/clock.py.
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PDF = HERE / "guest-a-pack.pdf"
TEXT = HERE / "guest-a-pack.txt"
EXPECTED_BYTES = 40972
EXPECTED_SHA256 = "323c02e2df2017f7ac53b9bb5bac7b25dc3ea401ce3e7f2d3917ce3e80bd1a59"
EXPECTED_STAMP = "2026-12-07 17:08 UTC"


def main() -> int:
    data = PDF.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    text = TEXT.read_text(encoding="utf-8")
    print(f"file=docs/checks/{PDF.name} size_bytes={len(data)}")
    print(f"sha256={digest}")
    ok_bytes = len(data) == EXPECTED_BYTES and digest == EXPECTED_SHA256
    ok_stamp = EXPECTED_STAMP in text
    print(f"expected_size_bytes={EXPECTED_BYTES} expected_sha256={EXPECTED_SHA256}")
    print(f"generated_at_stamp={EXPECTED_STAMP} present={ok_stamp}")
    print("RESULT=" + ("PASS" if ok_bytes and ok_stamp else "FAIL"))
    return 0 if ok_bytes and ok_stamp else 1


if __name__ == "__main__":
    sys.exit(main())
