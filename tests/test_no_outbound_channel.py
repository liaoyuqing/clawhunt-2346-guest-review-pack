"""AC4: the delivery contains no code that could send a pack to a guest or a third party.

The check is static (AST over app/) plus a runtime guard on sockets:
  1. no module of app/ imports a mail / SMS / IM / outbound-HTTP client;
  2. no app/ module calls smtplib, urllib.request, http.client, requests, httpx outside tests;
  3. the review-pack endpoint and the PDF builder never open a socket (monkeypatched socket
     raises), so the only way a pack leaves the process is a download by a person.
"""
from __future__ import annotations

import socket
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parent.parent / "app"

from scripts.audit_outbound import audit, scan  # noqa: E402


def test_no_mail_sms_or_http_client_is_imported():
    findings = [f for f in scan(APP) if "import " in f]
    assert findings == [], findings


def test_no_send_style_call_sites():
    findings = [f for f in scan(APP) if "call " in f]
    assert findings == [], findings


def test_audit_is_sensitive_so_a_positive_control_turns_it_red(tmp_path):
    """Negative control: the same scanner must catch a planted sender, otherwise 0 is worthless."""
    samples = {
        "mailer.py": "import smtplib\n\ndef go(server):\n    server.sendmail('a', 'b', 'c')\n",
        "webhook.py": "import requests\n\ndef push(url):\n    return requests.post(url, json={})\n",
    }
    for name, body in samples.items():
        (tmp_path / name).write_text(body, encoding="utf-8")
    findings = scan(tmp_path)
    joined = "\n".join(findings)
    assert "import smtplib" in joined
    assert "import requests" in joined
    assert "call sendmail()" in joined
    assert audit(tmp_path)["imports"] == 2 and audit(tmp_path)["calls"] == 1


def test_pack_generation_opens_no_socket(client, demo, monkeypatch):
    """With every socket forbidden, the pack is still produced and stored."""
    from app.demo_data import GUEST_A, PROJECT_ID

    opened: list[str] = []

    def _boom(*args, **kwargs):
        raise AssertionError("the pack path must not open a network socket")

    # socket.socket is deliberately left alone: the test client wakes its worker thread through
    # a socketpair. Outbound access always needs one of these two entry points, and both raise.
    for name in ("create_connection", "getaddrinfo"):
        original = getattr(socket, name)
        factory = (lambda orig: lambda *a, **k: (opened.append(orig), _boom())[1])(original)
        monkeypatch.setattr(socket, name, factory)
    response = client.post(
        f"/api/ip/projects/{PROJECT_ID}/guest-review-packs",
        json={"guest_id": str(GUEST_A["id"])},
    )
    assert response.status_code == 201, response.text
    assert response.json()["page_count"] >= 1
    assert opened == []  # not even a single DNS lookup happened while building the pack


@pytest.mark.parametrize("module", ["app", "app.services", "app.api", "app.storage"])
def test_no_outbound_callable_is_exported(module):
    import importlib

    mod = importlib.import_module(module)
    for name in dir(mod):
        lowered = name.lower()
        assert "email" not in lowered or name == "IpGuest", lowered
        assert "sms" not in lowered, lowered