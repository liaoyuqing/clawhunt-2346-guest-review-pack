"""Check that every excerpt line in impl-digest.md exists verbatim in its source file."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
TARGETS = {
    "1.": "app/services/review_pack.py",
    "2.": "app/services/review_pack.py",
    "3.": "app/services/review_pack.py",
    "4.": "scripts/audit_outbound.py",
    "5.": "app/services/pdf_builder.py",
    "6.": "scripts/run_code_acceptance.py",
    "7.": "app/schemas/guest.py",
    "8.": "app/services/clock.py",
    "9.": "docs/checks/run_pdf_digest.py",
    "10.": "app/services/docs_render.py",
    "11.": "scripts/run_code_acceptance.py",
    "12.": "docs/checks/compare_pack_pdfs.py",
}


def main() -> int:
    digest = (ROOT / "docs/checks/impl-digest.md").read_text(encoding="utf-8")
    bad = 0
    checked = 0
    for section in digest.split("\n## ")[1:]:
        key = section.split(" ", 1)[0]
        path = TARGETS.get(key)
        if not path:
            continue
        source = set((ROOT / path).read_text(encoding="utf-8").splitlines())
        inside_code = False
        for line in section.splitlines():
            stripped = line.strip()
            if stripped.startswith("```"):
                inside_code = not inside_code
                continue
            if not inside_code or not stripped or not line.startswith(" "):
                continue
            if stripped.startswith("# …"):
                continue
            checked += 1
            if line not in source:
                bad += 1
                print(f"MISMATCH section={key} path={path} line={line!r}")
    print(f"checked={checked} mismatch={bad}")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
