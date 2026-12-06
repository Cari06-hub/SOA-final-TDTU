"""Unit test OTP service (không cần database / SMTP)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient  # noqa: E402

from app import config, otp_logic  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app)


def test_generate_code_is_six_digits():
    codes = {otp_logic.generate_code() for _ in range(2000)}
    assert all(len(c) == 6 and c.isdigit() for c in codes)
    assert len(codes) > 1900  # ngẫu nhiên, gần như không lặp


def test_generate_code_keeps_leading_zeros():
    assert any(c.startswith("0") for c in (otp_logic.generate_code() for _ in range(5000)))


def test_hash_is_deterministic_and_peppered(monkeypatch):
    h1 = otp_logic.hash_code("123456")
    assert h1 == otp_logic.hash_code("123456") and len(h1) == 64
    assert h1 != otp_logic.hash_code("123457")
    monkeypatch.setattr(config, "OTP_PEPPER", "another-pepper")
    assert otp_logic.hash_code("123456") != h1


def test_ttl_never_exceeds_five_minutes():
    assert config.OTP_TTL_SECONDS <= 300


def test_internal_endpoints_require_internal_key():
    r = client.post("/internal/otp/verify", json={"ma_gd": "GD-TEST-1", "otp": "123456"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "INTERNAL_ONLY"


def test_validation_errors_are_reported_per_field():
    r = client.post("/internal/otp/verify", json={"ma_gd": "x", "otp": "12ab"},
                    headers={"X-Internal-Key": config.INTERNAL_API_KEY})
    assert r.status_code == 422
    details = r.json()["error"]["details"]
    assert "ma_gd" in details and "otp" in details


def test_request_id_is_echoed():
    r = client.post("/internal/otp/verify", json={}, headers={"X-Request-ID": "abc12345"})
    assert r.headers["X-Request-ID"] == "abc12345"
