"""Run the suite and write docs/checks/summary.json plus docs/checks/pytest.log.

pytest summaries disappear once pytest's own stdout is redirected on this host, so the suite
is run through the JUnit XML report, which keeps the outcome of every test either way.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
XML = HERE / "pytest-junit.xml"
LOG = HERE / "pytest.log"


def main() -> int:
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--junit-xml=docs/checks/pytest-junit.xml"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=600,
        cwd=ROOT,
    )
    # pytest writes the build host's name into the report; the committed evidence carries no
    # machine identity, so the attribute is removed before the XML is committed.
    XML.write_text(re.sub(r' hostname="[^"]*"', "", XML.read_text(encoding="utf-8")), encoding="utf-8")
    root = ET.parse(XML).getroot()
    suites = [root] if root.tag == "testsuite" else list(root)
    cases = [c for s in suites for c in s.iter("testcase")]
    failed = [c for c in cases if c.find("failure") is not None or c.find("error") is not None]
    skipped = [c for c in cases if c.find("skipped") is not None]
    per_file: dict[str, int] = {}
    for c in cases:
        name = (c.get("file") or c.get("classname") or "?").replace("tests/", "")
        per_file[name] = per_file.get(name, 0) + 1
    summary = {
        "exit_code": proc.returncode,
        "collected": len(cases),
        "passed": len(cases) - len(failed) - len(skipped),
        "failed": len(failed),
        "skipped": len(skipped),
        "per_file": per_file,
    }
    # pytest prints the junit path as an absolute path; strip this machine's checkout root so
    # the committed evidence never carries a local directory layout.
    stdout = proc.stdout.replace(str(ROOT) + os.sep, "").replace(str(ROOT), ".")
    LOG.write_text(
        "\n".join([f"pytest exit_code={proc.returncode}", json.dumps(summary, ensure_ascii=False, sort_keys=True), "", stdout.strip(), ""]),
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return 0 if proc.returncode == 0 and not failed else 1


if __name__ == "__main__":
    sys.exit(main())
