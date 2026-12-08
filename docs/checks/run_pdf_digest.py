"""Verify the committed pack PDFs without a database and without touching the system clock.

Usage (from the repository root):
  python docs/checks/run_pdf_digest.py            # ACCEPTANCE BASELINE: docs/checks/guest-a-pack.pdf
  python docs/checks/run_pdf_digest.py --sample   # DELIVERED SAMPLE: samples/guest-review-pack-sample.pdf

Which one is the acceptance baseline? The default mode, docs/checks/guest-a-pack.pdf, is the
artifact the acceptance criteria are judged against: it is rendered by the acceptance driver
itself with PACK_FIXED_NOW pinned to 2026-12-07 17:08 UTC, so re-running the acceptance run
reproduces it byte for byte. The --sample mode checks the file a buyer opens to see what a pack
looks like; it is rendered by python -m app.cli build-pack at app/demo_data.py
SAMPLE_GENERATED_AT = 2026-12-08 02:30 UTC.

The two are different artifacts at different header stamps, not two claims about one file, and
they differ by exactly 2 bytes (40972 vs 40974). docs/checks/compare_pack_pdfs.py proves where
those 2 bytes come from: only the page content stream differs, only its header stamp line, and
the delta is 1 byte in the object dictionary /Length plus 1 byte in the deflate stream.

Each mode prints size and sha256 and exits 0 only on a match, so a buyer can check the claimed
number in one command. Regeneration is covered by AC1 (same_input_same_sha256 /
same_input_same_bytes) and by tests/test_guest_review_pack.py; both pin the clock through
app/services/clock.py.
"""
from __future__ import annotations

import hashlib
import io
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
PDF = HERE / "guest-a-pack.pdf"
TEXT = HERE / "guest-a-pack.txt"
SAMPLE = ROOT / "samples" / "guest-review-pack-sample.pdf"
EXPECTED_BYTES = 40972
EXPECTED_SHA256 = "323c02e2df2017f7ac53b9bb5bac7b25dc3ea401ce3e7f2d3917ce3e80bd1a59"
EXPECTED_STAMP = "2026-12-07 17:08 UTC"
SAMPLE_BYTES = 40974
SAMPLE_SHA256 = "9b61f95596631503676bcdd3f5025f2951ae6d016523e2906a822c2ff2a02d38"
SAMPLE_STAMP = "2026-12-08 02:30 UTC"


def sample_text() -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(SAMPLE.read_bytes()))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def main() -> int:
    sample = "--sample" in sys.argv[1:]
    pdf = SAMPLE if sample else PDF
    size = SAMPLE_BYTES if sample else EXPECTED_BYTES
    expected = SAMPLE_SHA256 if sample else EXPECTED_SHA256
    stamp = SAMPLE_STAMP if sample else EXPECTED_STAMP
    data = pdf.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    text = sample_text() if sample else TEXT.read_text(encoding="utf-8")
    print(f"file={pdf.relative_to(ROOT).as_posix()} size_bytes={len(data)}")
    print(f"sha256={digest}")
    ok_bytes = len(data) == size and digest == expected
    ok_stamp = stamp in text
    print(f"expected_size_bytes={size} expected_sha256={expected}")
    print(f"generated_at_stamp={stamp} present={ok_stamp}")
    print("RESULT=" + ("PASS" if ok_bytes and ok_stamp else "FAIL"))
    return 0 if ok_bytes and ok_stamp else 1


if __name__ == "__main__":
    sys.exit(main())
