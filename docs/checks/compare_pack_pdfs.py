"""Explain, byte by byte, why the two committed pack PDFs differ in size.

Usage (from the repository root):
  python docs/checks/compare_pack_pdfs.py

There are two pack PDFs in this repository and they are NOT two claims about one file:

  docs/checks/guest-a-pack.pdf                  the ACCEPTANCE BASELINE
      rendered by scripts/run_code_acceptance.py with PACK_FIXED_NOW pinned to
      2026-12-07 17:08:00+00:00. It is the artifact the acceptance criteria are
      judged against, and it is the one to compare against when a buyer wants to
      check the recorded behaviour.

  samples/guest-review-pack-sample.pdf          the DELIVERED SAMPLE
      rendered by python -m app.cli build-pack at app/demo_data.py
      SAMPLE_GENERATED_AT = 2026-12-08 02:30 UTC. It is the file a buyer opens to
      see what a pack looks like.

They are different artifacts with a different header stamp, so their sizes differ
(40972 vs 40974 bytes). This script PROVES the exact source of that difference
instead of asserting that the files merely differ:

  1. every PDF object is compared; only the page content stream object differs,
  2. the content stream is decompressed and the single differing line is shown
     (it carries the header stamp),
  3. the byte delta is accounted for exactly: one byte comes from the /Length
     value in the object dictionary growing a decimal digit, one byte comes from
     the deflate-compressed stream itself being one byte longer,
  4. the trailer /ID, /CreationDate and every font object are proven identical, so
     the difference is neither a logic nor a data difference.

Exit code is 0 only when the delta is fully explained.
"""
from __future__ import annotations

import hashlib
import io
import re
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
BASELINE = HERE / "guest-a-pack.pdf"
SAMPLE = ROOT / "samples" / "guest-review-pack-sample.pdf"

EXPECTED_BASELINE_BYTES = 40972
EXPECTED_BASELINE_SHA256 = "323c02e2df2017f7ac53b9bb5bac7b25dc3ea401ce3e7f2d3917ce3e80bd1a59"
EXPECTED_SAMPLE_BYTES = 40974
EXPECTED_SAMPLE_SHA256 = "9b61f95596631503676bcdd3f5025f2951ae6d016523e2906a822c2ff2a02d38"

BASELINE_STAMP = "2026-12-07 17:08 UTC"
SAMPLE_STAMP = "2026-12-08 02:30 UTC"

OBJECT_RE = re.compile(rb"(\d+) 0 obj(.*?)endobj", re.S)


def objects(data: bytes) -> dict[int, bytes]:
    return {int(m.group(1)): m.group(2) for m in OBJECT_RE.finditer(data)}


def split_object(body: bytes) -> tuple[bytes, bytes]:
    """Split an object body into its dictionary header and its (compressed) stream bytes.

    The EOL that separates the `stream` keyword from the payload and the one in front of
    `endstream` are not part of the deflate data, so both are trimmed off here.
    """
    if b"stream" not in body:
        return body, b""
    head, _, rest = body.partition(b"stream")
    payload = rest.partition(b"endstream")[0]
    return head, payload.strip(b"\r\n")


def extracted_lines(data: bytes) -> list[str]:
    """Text layer of the pack, one entry per line (pypdf resolves the CID font to unicode)."""
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    return text.split("\n")


def header_line(lines: list[str], stamp: str) -> str:
    """The one text-layer line that carries the generation stamp."""
    for line in lines:
        if stamp in line:
            return line
    return ""


def only_stamp_differs(baseline_line: str, sample_line: str, baseline_stamp: str, sample_stamp: str) -> bool:
    """True when the two header lines are equal once the generation stamp is taken out."""
    if baseline_stamp not in baseline_line or sample_stamp not in sample_line:
        return False
    return baseline_line.replace(baseline_stamp, "<STAMP>") == sample_line.replace(sample_stamp, "<STAMP>")


def main() -> int:
    baseline = BASELINE.read_bytes()
    sample = SAMPLE.read_bytes()
    problems: list[str] = []

    print("file=docs/checks/guest-a-pack.pdf role=acceptance_baseline")
    print(f"size_bytes={len(baseline)} sha256={hashlib.sha256(baseline).hexdigest()}")
    print("file=samples/guest-review-pack-sample.pdf role=delivered_sample")
    print(f"size_bytes={len(sample)} sha256={hashlib.sha256(sample).hexdigest()}")
    delta = len(sample) - len(baseline)
    print(f"size_delta_bytes={delta}")

    if len(baseline) != EXPECTED_BASELINE_BYTES:
        problems.append("acceptance baseline size differs from the recorded value")
    if len(sample) != EXPECTED_SAMPLE_BYTES:
        problems.append("delivered sample size differs from the recorded value")
    if hashlib.sha256(baseline).hexdigest() != EXPECTED_BASELINE_SHA256:
        problems.append("acceptance baseline sha256 differs from the recorded value")
    if hashlib.sha256(sample).hexdigest() != EXPECTED_SAMPLE_SHA256:
        problems.append("delivered sample sha256 differs from the recorded value")

    # 1) which objects differ
    base_objects = objects(baseline)
    sample_objects = objects(sample)
    differing = sorted(
        num
        for num in set(base_objects) | set(sample_objects)
        if base_objects.get(num) != sample_objects.get(num)
    )
    identical = sorted(
        num
        for num in set(base_objects) & set(sample_objects)
        if base_objects.get(num) == sample_objects.get(num)
    )
    print(f"objects_total={len(set(base_objects) | set(sample_objects))} identical={len(identical)} differing={differing}")
    if differing != [4]:
        problems.append(f"expected only the page content stream to differ, got {differing}")

    # 2) the byte delta inside the differing object
    base_head, base_stream = split_object(base_objects[4])
    sample_head, sample_stream = split_object(sample_objects[4])
    head_delta = len(sample_head) - len(base_head)
    stream_delta = len(sample_stream) - len(base_stream)
    base_length = re.search(rb"/Length (\d+)", base_head)
    sample_length = re.search(rb"/Length (\d+)", sample_head)
    print(
        "object4_dict_bytes baseline={} sample={} delta={} (/Length {} vs {})".format(
            len(base_head),
            len(sample_head),
            head_delta,
            base_length.group(1).decode() if base_length else "?",
            sample_length.group(1).decode() if sample_length else "?",
        )
    )
    print(f"object4_stream_bytes baseline={len(base_stream)} sample={len(sample_stream)} delta={stream_delta}")
    if head_delta + stream_delta != delta:
        problems.append(
            f"object delta {head_delta}+{stream_delta} does not add up to the file delta {delta}"
        )

    # 3) the decompressed content stream differs in exactly one line: the header stamp
    base_plain = zlib.decompress(base_stream)
    sample_plain = zlib.decompress(sample_stream)
    base_lines = base_plain.split(b"\n")
    sample_lines = sample_plain.split(b"\n")
    differing_lines = [
        index
        for index, (left, right) in enumerate(zip(base_lines, sample_lines))
        if left != right
    ]
    print(
        f"decompressed_stream_bytes baseline={len(base_plain)} sample={len(sample_plain)} "
        f"lines={len(base_lines)} differing_lines={differing_lines}"
    )
    if len(base_plain) != len(sample_plain):
        problems.append("decompressed streams differ in length; the layout would not be stable")
    if len(differing_lines) != 1:
        problems.append(f"expected exactly one differing line, got {differing_lines}")
    else:
        print(f"differing_line_index={differing_lines[0]}")

    # 4) the extracted text layer: same body, different header stamp only
    base_text_lines = extracted_lines(baseline)
    sample_text_lines = extracted_lines(sample)
    base_header = header_line(base_text_lines, BASELINE_STAMP)
    sample_header = header_line(sample_text_lines, SAMPLE_STAMP)
    print(f"baseline_header_line={base_header}")
    print(f"sample_header_line={sample_header}")
    base_body = [line for line in base_text_lines if BASELINE_STAMP not in line]
    sample_body = [line for line in sample_text_lines if SAMPLE_STAMP not in line]
    print(
        f"text_layer_lines baseline={len(base_text_lines)} sample={len(sample_text_lines)} "
        f"body_identical={base_body == sample_body}"
    )
    if base_body != sample_body:
        problems.append("the text layer bodies differ; the two packs are not the same document")
    if not base_header or not sample_header:
        problems.append("the generation stamp was not found in one of the text layers")
    elif not only_stamp_differs(base_header, sample_header, BASELINE_STAMP, SAMPLE_STAMP):
        problems.append("the header lines differ by more than the generation stamp")

    # 5) the metadata that would otherwise make two runs of the SAME input differ is pinned
    for label, data in (("baseline", baseline), ("sample", sample)):
        creation = re.search(rb"/CreationDate \(([^)]*)\)", data)
        trailer = re.search(rb"/ID \[<([^>]*)><([^>]*)>\]", data)
        print(
            f"{label}_creation_date={creation.group(1).decode() if creation else '?'} "
            f"{label}_trailer_id={trailer.group(1).decode() if trailer else '?'}"
        )
    base_creation = re.search(rb"/CreationDate \(([^)]*)\)", baseline)
    sample_creation = re.search(rb"/CreationDate \(([^)]*)\)", sample)
    if base_creation and sample_creation and base_creation.group(1) != sample_creation.group(1):
        problems.append("CreationDate differs; the metadata is not pinned")
    base_id = re.search(rb"/ID \[<([^>]*)><([^>]*)>\]", baseline)
    sample_id = re.search(rb"/ID \[<([^>]*)><([^>]*)>\]", sample)
    if base_id and sample_id and base_id.groups() != sample_id.groups():
        problems.append("trailer /ID differs; the file identity is not pinned")

    print(f"delta_explanation=header_stamp_text_only (dict /Length digit={head_delta}, deflate stream={stream_delta})")
    print("acceptance_baseline=docs/checks/guest-a-pack.pdf")
    print("delivered_sample=samples/guest-review-pack-sample.pdf")
    if problems:
        for line in problems:
            print(f"PROBLEM: {line}")
        print("RESULT=FAIL")
        return 1
    print("RESULT=PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
