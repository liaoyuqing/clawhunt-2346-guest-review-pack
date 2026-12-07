"""Outbound-channel audit: prove by construction that this service cannot message anybody.

The scan walks every module of app/ with the AST and reports
  * imports of mail / SMS / IM / outbound HTTP clients,
  * calls whose name looks like a sender (sendmail, send_message, urlopen, ...).
It is imported by tests/test_no_outbound_channel.py and by scripts/run_code_acceptance.py, and
can also be run on its own:  python -m scripts.audit_outbound
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

FORBIDDEN_IMPORTS = {
    "smtplib", "email", "imaplib", "poplib", "requests", "httpx", "aiohttp",
    "urllib", "urllib.request", "urllib.error", "http.client", "socket",
    "wechatpy", "alibabacloud_dysmsapi", "twilio", "sendgrid", "telegram",
    "dingtalk", "feishu", "paramiko",
}
ALLOWED = {"urllib.parse"}  # string quoting only, no network entry point
SENDER_CALLS = {
    "sendmail", "send_message", "send_sms", "send_mail", "urlopen", "create_connection",
    "sendall", "connect",
}


def _modules(app_dir: Path) -> list[Path]:
    return sorted(p for p in app_dir.rglob("*.py") if "__pycache__" not in p.parts)


def find_outbound_imports(tree: ast.AST, rel: str) -> list[str]:
    """Every import of a mail / SMS / IM / HTTP module in one module's AST."""
    hits: list[str] = []
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            names = [node.module]
        for name in names:
            if name in ALLOWED:  # urllib.parse only quotes strings, it cannot open anything
                continue
            if name.split(".")[0] in FORBIDDEN_IMPORTS or name in FORBIDDEN_IMPORTS:
                hits.append(f"{rel}: import {name} (line {node.lineno})")
    return hits


def find_sender_call_sites(tree: ast.AST, rel: str) -> list[str]:
    """Every call whose name looks like a sender, e.g. sendmail() or urlopen()."""
    hits: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            label = getattr(node.func, "attr", None) or getattr(node.func, "id", None)
            if label in SENDER_CALLS:
                hits.append(f"{rel}: call {label}() (line {node.lineno})")
    return hits


def scan(app_dir: Path) -> list[str]:
    """Return one line per finding; an empty list means the rule holds."""
    hits: list[str] = []
    for path in _modules(app_dir):
        rel = str(path.relative_to(app_dir.parent))
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        hits.extend(find_outbound_imports(tree, rel))
        hits.extend(find_sender_call_sites(tree, rel))
    return hits


def audit(app_dir: Path) -> dict:
    hits = scan(app_dir)
    return {
        "imports": sum(1 for h in hits if "import " in h),
        "calls": sum(1 for h in hits if "call " in h),
        "findings": hits,
    }


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    result = audit(root / "app")
    for line in result["findings"]:
        print(line)
    print(f"findings={len(result['findings'])}")
    sys.exit(0 if not result["findings"] else 1)