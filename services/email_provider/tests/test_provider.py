"""Unit test Mock Email Provider (không cần SMTP: việc gửi thật được thay bằng hàm giả)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from provider import main  # noqa: E402

KEY = {"X-API-Key": main.API_KEY}


def body(to="user@example.com"):
    return {"from_address": "iBanking <no-reply@ibanking.local>", "to_address": to,
            "subject": "Xin chào", "text_body": "Nội dung", "metadata": {"ma_gd": "GD-TEST"}}


@pytest.fixture(autouse=True)
def fresh_state(monkeypatch):
    sent, hooks = [], []
    monkeypatch.setattr(main, "_smtp_send", lambda email, mid: sent.append((email.to_address, mid)))
    monkeypatch.setattr(main, "_send_webhook", lambda event: hooks.append(event))
    main._calls.clear()
    main._idempotency.clear()
    main._messages.clear()
    yield sent, hooks


client = TestClient(main.app)


def test_rejects_invalid_api_key():
    r = client.post("/v1/emails", json=body(), headers={"X-API-Key": "wrong"})
    assert r.status_code == 401


def test_accepts_and_reports_delivery_by_webhook(fresh_state):
    sent, hooks = fresh_state
    r = client.post("/v1/emails", json=body(), headers=KEY)
    assert r.status_code == 202 and r.json()["status"] == "queued"
    mid = r.json()["id"]
    assert sent == [("user@example.com", mid)]
    assert hooks[0]["type"] == "email.delivered" and hooks[0]["data"]["id"] == mid
    assert hooks[0]["data"]["metadata"] == {"ma_gd": "GD-TEST"}
    assert client.get(f"/v1/emails/{mid}", headers=KEY).json()["status"] == "delivered"


def test_idempotency_key_prevents_duplicate_email(fresh_state):
    sent, _ = fresh_state
    h = {**KEY, "Idempotency-Key": "OTP:GD-1:42"}
    first = client.post("/v1/emails", json=body(), headers=h)
    second = client.post("/v1/emails", json=body(), headers=h)
    assert first.json()["id"] == second.json()["id"]
    assert second.headers.get("Idempotent-Replayed") == "true"
    assert len(sent) == 1


def test_rate_limit_returns_429_with_retry_after(monkeypatch):
    monkeypatch.setattr(main, "RATE_LIMIT_PER_MINUTE", 3)
    codes = [client.post("/v1/emails", json=body(), headers=KEY).status_code for _ in range(4)]
    assert codes == [202, 202, 202, 429]
    r = client.post("/v1/emails", json=body(), headers=KEY)
    assert int(r.headers["Retry-After"]) >= 1


def test_simulated_provider_error():
    r = client.post("/v1/emails", json=body("x@fail.test"), headers=KEY)
    assert r.status_code == 500


def test_bounce_is_reported_by_webhook(fresh_state):
    sent, hooks = fresh_state
    r = client.post("/v1/emails", json=body("ghost@bounce.test"), headers=KEY)
    assert r.status_code == 202
    assert sent == []
    assert hooks[0]["type"] == "email.bounced"


def test_webhook_signature_depends_on_body_and_timestamp():
    s = main.sign(b'{"a":1}', "100")
    assert s.startswith("sha256=") and s == main.sign(b'{"a":1}', "100")
    assert s != main.sign(b'{"a":2}', "100") and s != main.sign(b'{"a":1}', "101")
