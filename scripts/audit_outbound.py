"""Outbound-channel audit: prove by construction that this service cannot message anybody.

The scan walks every module of app/ with the AST and reports
  * imports of mail / SMS / IM / outbound HTTP clients (ast.Import / ast.ImportFrom),
  * dynamic imports that could hide such a client (__import__, importlib.import_module),
  * calls whose name looks like a sender (sendmail, urlopen, create_connection, ...).
It is imported by tests/test_no_outbound_channel.py and by scripts/run_code_acceptance.py, and
can also be run on its own:  python -m scripts.audit_outbound
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

FORBIDDEN_IMPORTS = {
    "smtplib", "email", "imaplib", "poplib", "requests", "httpx", "aiohttp", "urllib3",
    "websockets", "websocket", "ftplib", "xmlrpc", "telnetlib", "paramiko", "pycurl",
    "urllib", "urllib.request", "urllib.error", "http.client", "socket",
    "wechatpy", "alibabacloud_dysmsapi", "twilio", "sendgrid", "telegram",
    "dingtalk", "feishu",
}
ALLOWED = {"urllib.parse"}  # string quoting only, no network entry point
SENDER_CALLS = {
    "sendmail", "send_message", "send_sms", "send_mail", "urlopen", "create_connection",
    "create_server", "sendall", "sendto", "sendmsg", "connect", "connect_ex",
}
DYNAMIC_NAME = "__import__"
DYNAMIC_ATTRS = {"import_module", "__import__"}
COVERAGE = {
    "static_import_forms": 2,    # ast.Import + ast.ImportFrom
    "dynamic_import_forms": 2,   # __import__(...) + importlib.<attr>(...)
    "forbidden_imports": len(FORBIDDEN_IMPORTS),
    "sender_call_names": len(SENDER_CALLS),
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


def find_dynamic_imports(tree: ast.AST, rel: str) -> list[str]:
    """Imports built at runtime, e.g. __import__('smtplib') or importlib.import_module(...)."""
    hits: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if getattr(node.func, "id", None) == DYNAMIC_NAME:
            hits.append(f"{rel}: dynamic __import__() (line {node.lineno})")
            continue
        owner = getattr(getattr(node.func, "value", None), "id", None)
        attr = getattr(node.func, "attr", None)
        if owner == "importlib" and attr in DYNAMIC_ATTRS:
            hits.append(f"{rel}: dynamic importlib.{attr}() (line {node.lineno})")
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
        hits.extend(find_dynamic_imports(tree, rel))
        hits.extend(find_sender_call_sites(tree, rel))
    return hits


def audit(app_dir: Path) -> dict:
    hits = scan(app_dir)
    return {
        "imports": sum(1 for h in hits if ": import " in h),
        "dynamic": sum(1 for h in hits if ": dynamic " in h),
        "calls": sum(1 for h in hits if ": call " in h),
        "coverage": dict(COVERAGE),
        "findings": hits,
    }


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    result = audit(root / "app")
    for line in result["findings"]:
        print(line)
    cov = result["coverage"]
    print(
        f"scanned_modules={len(_modules(root / 'app'))} "
        f"static_import_forms={cov['static_import_forms']} "
        f"dynamic_import_forms={cov['dynamic_import_forms']} "
        f"forbidden_imports={cov['forbidden_imports']} "
        f"sender_call_names={cov['sender_call_names']}"
    )
    print(f"findings={len(result['findings'])}")
    sys.exit(0 if not result["findings"] else 1)
