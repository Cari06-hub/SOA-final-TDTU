"""Test end-to-end cho phần thông báo (Unit 18-22).

Kiểm tra cả luồng thành công lẫn các lỗi một phần (partial failure) khi nhà cung cấp email bên thứ ba:
  * nhận email rồi báo "delivered" qua webhook          -> nhật ký email chuyển sang DELIVERED
  * nhận email nhưng hộp thư không tồn tại (bounce)     -> giao dịch vẫn tạo được, nhật ký BOUNCED
  * trả lỗi 5xx                                          -> tạo giao dịch thất bại, học phí được nhả giữ chỗ
Mọi request đi qua API Gateway; riêng phần idempotency gọi thẳng nhà cung cấp (cổng 9000, chỉ có khi chạy local; với Docker test này được bỏ qua).
"""
import hashlib
import hmac
import json
import os
import time
import uuid

import pytest
import requests

from helpers import (BASE_URL, Api, create_payment, fee_status, login, mails_for, new_fee,
                     new_user, pay, uid)

PROVIDER_URL = os.getenv("EMAIL_PROVIDER_URL", "http://localhost:9000")
PROVIDER_KEY = os.getenv("EMAIL_PROVIDER_API_KEY", "dev-only-provider-api-key")
WEBHOOK_SECRET = os.getenv("EMAIL_WEBHOOK_SECRET", "dev-only-webhook-secret")


@pytest.fixture(scope="module")
def provider_mode(adm):
    _, body = adm.get("/api/v1/notifications/stats", expect=200)
    if body["data"]["kenh_hien_tai"] != "PROVIDER":
        pytest.skip("OTP Service đang gửi email thẳng qua SMTP (EMAIL_TRANSPORT=smtp)")


def user_with_email(adm: Api, domain: str, balance: int = 50_000_000) -> tuple[Api, dict]:
    name = "n_" + uid(8)
    _, body = adm.post("/api/v1/users", {
        "username": name, "password": "secret123", "ho_ten": f"Test {name}", "sdt": "0912345678",
        "email": f"{name}@{domain}", "so_du_kha_dung": balance}, expect=201)
    return login(name, "secret123"), body["data"]


def email_logs(adm: Api, ma_gd: str) -> list[dict]:
    return adm.get(f"/api/v1/notifications?ma_gd={ma_gd}", expect=200)[1]["data"]


def wait_for_status(adm: Api, ma_gd: str, loai: str, expected: str, timeout: float = 15) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        for log in email_logs(adm, ma_gd):
            if log["loai"] == loai and log["trang_thai"] == expected:
                return log
        time.sleep(0.3)
    raise AssertionError(f"Email {loai} của {ma_gd} không chuyển sang {expected}: {email_logs(adm, ma_gd)}")


def signed_headers(body: bytes, ts: str | None = None) -> dict:
    ts = ts or str(int(time.time()))
    mac = hmac.new(WEBHOOK_SECRET.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    return {"Content-Type": "application/json", "X-Webhook-Timestamp": ts, "X-Webhook-Signature": "sha256=" + mac}


# ----------------------------------------------------------------------------- JWT & phân quyền (Unit 18)

def test_notification_api_requires_jwt_and_admin_role(adm):
    status, body = Api().get("/api/v1/notifications/me")
    assert status == 401 and body["error"]["code"] == "UNAUTHORIZED"
    status, body = Api("abc.def.ghi").get("/api/v1/notifications/me")
    assert status == 401 and body["error"]["code"] == "INVALID_TOKEN"

    user, _ = new_user(adm, 1_000)
    user.get("/api/v1/notifications/me", expect=200)
    status, body = user.get("/api/v1/notifications")
    assert status == 403 and body["error"]["code"] == "FORBIDDEN"
    adm.get("/api/v1/notifications", expect=200)


# ----------------------------------------------------------------------------- luồng đầy đủ (Unit 22)

def test_full_payment_flow_emails_are_delivered_and_confirmed_by_webhook(adm, provider_mode):
    user, info = new_user(adm, 50_000_000)
    fee = new_fee(adm, 9_000_000)
    tx = pay(user, fee["ma_hp"])
    assert tx["trang_thai"] == "SUCCESS"

    otp_log = wait_for_status(adm, tx["ma_gd"], "OTP", "DELIVERED")
    receipt = wait_for_status(adm, tx["ma_gd"], "PAYMENT_SUCCESS", "DELIVERED")
    for log in (otp_log, receipt):
        assert log["kenh"] == "PROVIDER" and log["ma_tham_chieu"].startswith("msg_")
        assert log["nguoi_nhan"] == info["email"]


def test_user_only_sees_own_notifications(adm, provider_mode):
    a, a_info = new_user(adm, 50_000_000)
    b, _ = new_user(adm, 50_000_000)
    pay(a, new_fee(adm, 1_000_000)["ma_hp"])
    pay(b, new_fee(adm, 1_000_000)["ma_hp"])

    mine = a.get("/api/v1/notifications/me", expect=200)[1]["data"]
    assert {m["loai"] for m in mine} >= {"OTP"}
    assert all(m["nguoi_nhan"] == a_info["email"] for m in mine)
    assert all("loi" not in m and "ma_tham_chieu" not in m for m in mine)  # không lộ thông tin nội bộ


# ----------------------------------------------------------------------------- lỗi một phần (partial failure)

def test_bounced_email_does_not_break_transaction_but_is_recorded(adm, provider_mode):
    user, _ = user_with_email(adm, "bounce.test")
    fee = new_fee(adm, 2_000_000)
    status, body = create_payment(user, fee["ma_hp"])
    assert status == 201, body                     # nhà cung cấp đã nhận yêu cầu -> giao dịch chờ OTP
    ma_gd = body["data"]["ma_gd"]
    log = wait_for_status(adm, ma_gd, "OTP", "BOUNCED")
    assert log["loi"]
    user.post(f"/api/v1/payments/{ma_gd}/cancel", expect=200)
    assert fee_status(adm, fee["ma_hp"]) == "CHUA_THANH_TOAN"


def test_provider_failure_fails_payment_and_releases_fee(adm, provider_mode):
    user, _ = user_with_email(adm, "fail.test")
    fee = new_fee(adm, 3_000_000)
    status, body = create_payment(user, fee["ma_hp"])
    assert status == 502 and body["error"]["code"] == "EMAIL_PROVIDER_ERROR", body

    # Bù trừ: học phí được nhả giữ chỗ nên người khác vẫn thanh toán được
    assert fee_status(adm, fee["ma_hp"]) == "CHUA_THANH_TOAN"
    other, _ = new_user(adm, 50_000_000)
    assert pay(other, fee["ma_hp"])["trang_thai"] == "SUCCESS"

    failed = [m for m in adm.get("/api/v1/notifications?trang_thai=FAILED&limit=200", expect=200)[1]["data"]
              if m["nguoi_nhan"] == user.get("/api/v1/users/me", expect=200)[1]["data"]["email"]]
    assert failed and failed[0]["loi"].startswith("EMAIL_PROVIDER_ERROR")


# ----------------------------------------------------------------------------- webhook & idempotency (Unit 20)

def test_webhook_through_gateway_requires_valid_signature():
    body = json.dumps({"id": "evt_" + uid(8), "type": "email.delivered", "data": {"id": "msg_x"}}).encode()
    r = requests.post(BASE_URL + "/webhooks/email-provider", data=body, headers={"Content-Type": "application/json"})
    assert r.status_code == 401
    r = requests.post(BASE_URL + "/webhooks/email-provider", data=body,
                      headers={**signed_headers(body), "X-Webhook-Signature": "sha256=" + "0" * 64})
    assert r.status_code == 401
    assert requests.get(BASE_URL + "/webhooks/email-provider").status_code == 405


def test_webhook_event_is_applied_only_once(adm, provider_mode):
    user, _ = new_user(adm, 50_000_000)
    tx = pay(user, new_fee(adm, 1_000_000)["ma_hp"])
    log = wait_for_status(adm, tx["ma_gd"], "OTP", "DELIVERED")

    event_id = "evt_" + uuid.uuid4().hex[:16]
    body = json.dumps({"id": event_id, "type": "email.bounced",
                       "data": {"id": log["ma_tham_chieu"], "reason": "test"}}).encode()
    first = requests.post(BASE_URL + "/webhooks/email-provider", data=body, headers=signed_headers(body)).json()
    again = requests.post(BASE_URL + "/webhooks/email-provider", data=body, headers=signed_headers(body)).json()
    assert first["data"] == {"matched": True, "trang_thai": "BOUNCED"}
    assert again["data"] == {"duplicate": True}


def test_provider_idempotency_key_prevents_duplicate_email(provider_mode):
    subject = f"Idempotency {uid(8)}"
    payload = {"from_address": "test@ibanking.local", "to_address": "idem@test.local", "subject": subject,
               "text_body": "hello"}
    headers = {"X-API-Key": PROVIDER_KEY, "Idempotency-Key": "test-" + uid(8)}
    try:
        requests.get(PROVIDER_URL + "/health", timeout=3)
    except requests.RequestException:
        pytest.skip(f"Nhà cung cấp email không mở ra máy host ({PROVIDER_URL}); khi chạy Docker nó chỉ nằm trong mạng nội bộ")
    r1 = requests.post(PROVIDER_URL + "/v1/emails", json=payload, headers=headers, timeout=10)
    r2 = requests.post(PROVIDER_URL + "/v1/emails", json=payload, headers=headers, timeout=10)
    assert r1.status_code == r2.status_code == 202
    assert r1.json()["id"] == r2.json()["id"] and r2.headers.get("Idempotent-Replayed") == "true"
    time.sleep(1)
    assert len(mails_for(subject.split()[1])) == 1

    bad = requests.post(PROVIDER_URL + "/v1/emails", json=payload, headers={"X-API-Key": "wrong"}, timeout=10)
    assert bad.status_code == 401
