"""Unit test: xác thực JWT (Unit 18), gọi nhà cung cấp email (Unit 19-20) và chữ ký webhook.

Không cần database / SMTP / nhà cung cấp thật: các lời gọi HTTP được thay bằng hàm giả.
"""
import hashlib
import hmac
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import httpx  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from jose import jwt  # noqa: E402

from app import config, email_provider  # noqa: E402
from app.errors import ApiError  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app)


def token(role="USER", secret=None, exp_offset=3600, issuer="ibanking-auth"):
    now = int(time.time())
    claims = {"sub": 7, "username": "tuananh", "role": role, "email": "a@test.local",
              "iat": now, "exp": now + exp_offset, "iss": issuer}
    return jwt.encode(claims, secret or config.JWT_SECRET, algorithm="HS256")


def auth(t):
    return {"Authorization": f"Bearer {t}"}


# ----------------------------------------------------------------------------- JWT (Unit 18)

@pytest.mark.parametrize("headers,code", [
    ({}, "UNAUTHORIZED"),
    (auth("not-a-jwt"), "INVALID_TOKEN"),
    (auth(token(secret="other-secret")), "INVALID_TOKEN"),
    (auth(token(issuer="someone-else")), "INVALID_TOKEN"),
    (auth(token(exp_offset=-10)), "TOKEN_EXPIRED"),
])
def test_protected_endpoint_rejects_bad_tokens(headers, code):
    r = client.get("/api/v1/notifications/me", headers=headers)
    assert r.status_code == 401
    assert r.json()["error"]["code"] == code
    assert r.headers["WWW-Authenticate"] == "Bearer"


@pytest.mark.parametrize("path", ["/api/v1/notifications", "/api/v1/notifications/stats"])
def test_admin_endpoints_forbid_normal_users(path):
    r = client.get(path, headers=auth(token(role="USER")))
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "FORBIDDEN"


def test_decode_token_reads_claims_issued_by_auth_service():
    from app.security import decode_token
    c = decode_token(token(role="ADMIN"))
    assert c["sub"] == 7 and c["role"] == "ADMIN" and c["email"] == "a@test.local"


# ----------------------------------------------------------------------------- client nhà cung cấp (Unit 19-20)

class FakeResponse:
    def __init__(self, status, body=None, headers=None):
        self.status_code, self._body, self.headers = status, body or {}, headers or {}
        self.text = str(self._body)

    def json(self):
        return self._body


EMAIL = email_provider.OutgoingEmail(kind="OTP", to="a@test.local", subject="OTP", text="123456",
                                     html="<b>123456</b>", ma_gd="GD-1", tags={"log_id": "9"})


@pytest.fixture
def calls(monkeypatch):
    monkeypatch.setattr(email_provider.time, "sleep", lambda s: None)
    recorded = []

    def install(*responses):
        queue = list(responses)

        def fake_post(url, json, headers, timeout, **_):
            recorded.append({"url": url, "json": json, "headers": headers, "timeout": timeout})
            item = queue.pop(0)
            if isinstance(item, Exception):
                raise item
            return item
        monkeypatch.setattr(email_provider.httpx, "post", fake_post)
        return recorded
    return install


def test_maps_internal_model_to_provider_format():
    p = email_provider.to_provider_payload(EMAIL)
    assert p["to_address"] == "a@test.local" and p["text_body"] == "123456" and p["html_body"] == "<b>123456</b>"
    assert p["from_address"] == config.MAIL_FROM
    assert p["metadata"] == {"loai": "OTP", "log_id": "9", "ma_gd": "GD-1"}


def test_success_sends_api_key_idempotency_key_and_timeout(calls):
    rec = calls(FakeResponse(202, {"id": "msg_1", "status": "queued"}))
    assert email_provider.send(EMAIL, "OTP:GD-1:5") == "msg_1"
    assert rec[0]["url"].endswith("/v1/emails")
    assert rec[0]["headers"] == {"X-API-Key": config.EMAIL_PROVIDER_API_KEY, "Idempotency-Key": "OTP:GD-1:5"}
    assert rec[0]["timeout"] == config.EMAIL_PROVIDER_TIMEOUT


def test_retries_server_errors_with_same_idempotency_key(calls):
    rec = calls(FakeResponse(500), httpx.ConnectError("boom"), FakeResponse(202, {"id": "msg_2"}))
    assert email_provider.send(EMAIL, "KEY-1") == "msg_2"
    assert len(rec) == 3 and {c["headers"]["Idempotency-Key"] for c in rec} == {"KEY-1"}


def _error_of(fn):
    with pytest.raises(ApiError) as e:
        fn()
    return e.value


def test_provider_unreachable_becomes_503(calls):
    calls(*[httpx.ConnectTimeout("timeout")] * config.EMAIL_PROVIDER_MAX_ATTEMPTS)
    err = _error_of(lambda: email_provider.send(EMAIL, "K"))
    assert (err.http_status, err.code) == (503, "EMAIL_PROVIDER_UNAVAILABLE")


def test_provider_5xx_after_retries_becomes_502(calls):
    calls(*[FakeResponse(503)] * config.EMAIL_PROVIDER_MAX_ATTEMPTS)
    err = _error_of(lambda: email_provider.send(EMAIL, "K"))
    assert (err.http_status, err.code) == (502, "EMAIL_PROVIDER_ERROR")


def test_invalid_api_key_is_not_retried(calls):
    rec = calls(FakeResponse(401))
    err = _error_of(lambda: email_provider.send(EMAIL, "K"))
    assert (err.http_status, err.code, len(rec)) == (502, "EMAIL_PROVIDER_AUTH_FAILED", 1)


def test_rate_limit_is_reported_with_retry_after(calls):
    calls(FakeResponse(429, headers={"Retry-After": "17"}))
    err = _error_of(lambda: email_provider.send(EMAIL, "K"))
    assert (err.http_status, err.code, err.details) == (429, "EMAIL_RATE_LIMITED", {"retry_after": 17})


def test_other_4xx_is_rejected(calls):
    calls(FakeResponse(422))
    err = _error_of(lambda: email_provider.send(EMAIL, "K"))
    assert (err.http_status, err.code) == (502, "EMAIL_PROVIDER_REJECTED")


# ----------------------------------------------------------------------------- webhook (Unit 20)

def _signed(body: bytes, ts: str, secret=None):
    mac = hmac.new((secret or config.EMAIL_WEBHOOK_SECRET).encode(), f"{ts}.".encode() + body, hashlib.sha256)
    return {"X-Webhook-Timestamp": ts, "X-Webhook-Signature": "sha256=" + mac.hexdigest(),
            "Content-Type": "application/json"}


@pytest.mark.parametrize("make_headers", [
    lambda b: {},
    lambda b: _signed(b, str(int(time.time())), secret="wrong-secret"),
    lambda b: _signed(b, str(int(time.time()) - 3600)),            # quá hạn -> chống phát lại
    lambda b: {**_signed(b, str(int(time.time()))), "X-Webhook-Signature": "sha256=00"},
])
def test_webhook_rejects_unsigned_or_forged_requests(make_headers):
    body = b'{"id":"evt_1","type":"email.delivered","data":{"id":"msg_1"}}'
    r = client.post("/webhooks/email-provider", content=body, headers=make_headers(body))
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "INVALID_SIGNATURE"


def test_webhook_rejects_malformed_event_even_if_signed():
    body = b'{"hello":"world"}'
    r = client.post("/webhooks/email-provider", content=body, headers=_signed(body, str(int(time.time()))))
    assert r.status_code == 400 and r.json()["error"]["code"] == "INVALID_EVENT"
