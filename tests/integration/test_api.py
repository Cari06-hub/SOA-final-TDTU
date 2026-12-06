"""Test tích hợp các API chính qua API Gateway (hệ thống đang chạy thật)."""
import time
import uuid

import requests

from helpers import BASE_URL, Api, balance, create_payment, fee_status, login, mails_for, new_fee, new_user, otp_for, pay


# ---------------------------------------------------------------- đăng nhập & tài khoản

def test_login_wrong_password_returns_401():
    status, body = Api().post("/api/v1/auth/login", {"username": "tuananh", "password": "sai-mat-khau"})
    assert status == 401
    assert body["error"]["code"] == "INVALID_CREDENTIALS"


def test_login_missing_fields_returns_422():
    status, body = Api().post("/api/v1/auth/login", {"username": "tuananh"})
    assert status == 422
    assert "password" in body["error"]["details"]


def test_me_returns_payer_info(adm):
    api, user = new_user(adm, 1_000_000)
    _, body = api.get("/api/v1/users/me", expect=200)
    me = body["data"]
    assert me["ho_ten"] == user["ho_ten"] and me["email"] == user["email"] and me["sdt"] == user["sdt"]
    assert me["so_du_kha_dung"] == 1_000_000


def test_protected_endpoints_require_token():
    for path in ["/api/v1/users/me", "/api/v1/students/52400001", "/api/v1/payments"]:
        status, body = Api().get(path)
        assert status == 401, path
    status, _ = Api(token="abc.def.ghi").get("/api/v1/users/me")
    assert status == 401


def test_admin_endpoints_forbidden_for_normal_user(adm):
    api, _ = new_user(adm, 0)
    assert api.get("/api/v1/users")[0] == 403


def test_internal_endpoints_not_exposed_by_gateway():
    r = requests.post(BASE_URL + "/internal/accounts/1/debit", json={"ma_gd": "GD-HACK", "amount": 1},
                      headers={"X-Internal-Key": "dev-only-internal-key"}, timeout=5)
    assert r.status_code == 404


def test_every_response_has_request_id():
    r = requests.get(BASE_URL + "/api/v1/users/me", timeout=5)
    assert r.headers.get("X-Request-ID")
    r = requests.get(BASE_URL + "/api/v1/users/me", headers={"X-Request-ID": "trace-test-123456"}, timeout=5)
    assert r.headers["X-Request-ID"] == "trace-test-123456"


# ---------------------------------------------------------------- tra cứu học phí

def test_lookup_student_and_outstanding_fee(adm):
    fee = new_fee(adm, 7_000_000)
    api, _ = new_user(adm, 0)
    _, body = api.get(f"/api/v1/students/{fee['mssv']}", expect=200)
    d = body["data"]
    assert d["ho_ten"] == fee["ho_ten_sv"]
    assert d["hoc_phi_can_thanh_toan"]["ma_hp"] == fee["ma_hp"]
    assert d["hoc_phi_can_thanh_toan"]["so_tien"] == 7_000_000


def test_lookup_unknown_and_invalid_mssv(adm):
    api, _ = new_user(adm, 0)
    assert api.get("/api/v1/students/99999998")[1]["error"]["code"] == "STUDENT_NOT_FOUND"
    assert api.get("/api/v1/students/abc")[0] == 400


# ---------------------------------------------------------------- luồng thanh toán

def test_full_payment_flow_updates_everything(adm):
    fee = new_fee(adm, 4_000_000)
    api, user = new_user(adm, 10_000_000)

    tx = pay(api, fee["ma_hp"])

    assert tx["trang_thai"] == "SUCCESS"
    assert tx["so_du_sau"] == 6_000_000
    assert balance(api) == 6_000_000                                  # trừ tiền
    assert fee_status(adm, fee["ma_hp"]) == "DA_THANH_TOAN"           # gạch nợ
    _, hist = api.get("/api/v1/payments", expect=200)                 # lịch sử
    assert hist["data"][0]["ma_gd"] == tx["ma_gd"]
    _, ledger = api.get("/api/v1/users/me/balance-history", expect=200)
    assert ledger["data"][0]["loai"] == "DEBIT" and ledger["data"][0]["ma_gd"] == tx["ma_gd"]
    steps = [e["buoc"] for e in tx["su_kien"] if e["ket_qua"] == "OK"]
    assert steps[:7] == ["CREATED", "FEE_HOLD", "OTP_SENT", "OTP_VERIFIED", "DEBIT", "FEE_SETTLED", "COMPLETED"]
    for _ in range(30):                                               # email xác nhận (bất đồng bộ)
        if any("thành công" in s for s in mails_for(tx["ma_gd"])):
            break
        time.sleep(0.3)
    assert any("thành công" in s for s in mails_for(tx["ma_gd"]))


def test_pay_for_another_student_is_allowed(adm):
    fee = new_fee(adm, 1_000_000)
    api, _ = new_user(adm, 2_000_000)
    assert pay(api, fee["ma_hp"])["mssv"] == fee["mssv"]


def test_cannot_pay_already_paid_fee(adm):
    fee = new_fee(adm, 1_000_000)
    a, _ = new_user(adm, 5_000_000)
    pay(a, fee["ma_hp"])
    status, body = create_payment(a, fee["ma_hp"])
    assert status == 409 and body["error"]["code"] == "FEE_ALREADY_PAID"


def test_insufficient_balance_is_rejected_before_otp(adm):
    fee = new_fee(adm, 9_000_000)
    api, _ = new_user(adm, 1_000_000)
    status, body = create_payment(api, fee["ma_hp"])
    assert status == 422 and body["error"]["code"] == "INSUFFICIENT_BALANCE"
    assert fee_status(adm, fee["ma_hp"]) == "CHUA_THANH_TOAN"


def test_validation_errors_on_payment(adm):
    api, _ = new_user(adm, 0)
    assert api.post("/api/v1/payments", {"ma_hp": "!!"})[0] == 422
    assert api.post("/api/v1/payments", {"ma_hp": "HP-KHONG-TON-TAI"})[1]["error"]["code"] == "FEE_NOT_FOUND"


# ---------------------------------------------------------------- OTP

def test_otp_wrong_then_locked_after_max_attempts(adm):
    fee = new_fee(adm, 1_000_000)
    api, _ = new_user(adm, 5_000_000)
    _, body = create_payment(api, fee["ma_hp"])
    gd = body["data"]["ma_gd"]
    real = otp_for(gd)
    wrong = "000000" if real != "000000" else "111111"
    for remaining in [4, 3, 2, 1]:
        status, b = api.post(f"/api/v1/payments/{gd}/confirm", {"otp": wrong})
        assert status == 400 and b["error"]["details"]["remaining_attempts"] == remaining
    status, b = api.post(f"/api/v1/payments/{gd}/confirm", {"otp": wrong})
    assert status == 423 and b["error"]["code"] == "OTP_LOCKED"
    # OTP đúng sau khi bị khóa cũng không dùng được, học phí được mở lại, không trừ tiền
    status, b = api.post(f"/api/v1/payments/{gd}/confirm", {"otp": real})
    assert status == 409 and b["error"]["code"] == "TRANSACTION_CLOSED"
    assert fee_status(adm, fee["ma_hp"]) == "CHUA_THANH_TOAN"
    assert balance(api) == 5_000_000


def test_otp_is_single_use_and_confirm_is_idempotent(adm):
    fee = new_fee(adm, 1_000_000)
    api, _ = new_user(adm, 5_000_000)
    tx = pay(api, fee["ma_hp"])
    status, body = api.post(f"/api/v1/payments/{tx['ma_gd']}/confirm", {"otp": "123456"})
    assert status == 200 and body["data"]["trang_thai"] == "SUCCESS"   # trả lại kết quả cũ
    assert balance(api) == 4_000_000                                    # không trừ lần 2


def test_otp_resend_has_cooldown(adm):
    fee = new_fee(adm, 1_000_000)
    api, _ = new_user(adm, 5_000_000)
    _, body = create_payment(api, fee["ma_hp"])
    status, b = api.post(f"/api/v1/payments/{body['data']['ma_gd']}/otp/resend")
    assert status == 429 and b["error"]["details"]["retry_after_seconds"] > 0


def test_otp_expiry_is_five_minutes(adm):
    fee = new_fee(adm, 1_000_000)
    api, _ = new_user(adm, 5_000_000)
    _, body = create_payment(api, fee["ma_hp"])
    from datetime import datetime
    created = datetime.fromisoformat(body["data"]["ngay_tao"].replace("Z", "+00:00"))
    expires = datetime.fromisoformat(body["data"]["otp_het_han_luc"].replace("Z", "+00:00"))
    assert 290 <= (expires - created).total_seconds() <= 301


def test_cancel_releases_fee_for_others(adm):
    fee = new_fee(adm, 1_000_000)
    a, _ = new_user(adm, 5_000_000)
    b, _ = new_user(adm, 5_000_000)
    _, body = create_payment(a, fee["ma_hp"])
    assert create_payment(b, fee["ma_hp"])[1]["error"]["code"] == "FEE_LOCKED"
    a.post(f"/api/v1/payments/{body['data']['ma_gd']}/cancel", expect=200)
    assert pay(b, fee["ma_hp"])["trang_thai"] == "SUCCESS"


def test_idempotency_key_returns_same_transaction(adm):
    fee = new_fee(adm, 1_000_000)
    api, _ = new_user(adm, 5_000_000)
    key = str(uuid.uuid4())
    s1, b1 = create_payment(api, fee["ma_hp"], key)
    s2, b2 = create_payment(api, fee["ma_hp"], key)
    assert (s1, s2) == (201, 200)
    assert b1["data"]["ma_gd"] == b2["data"]["ma_gd"]


def test_user_cannot_see_others_transaction(adm):
    fee = new_fee(adm, 1_000_000)
    a, _ = new_user(adm, 5_000_000)
    b, _ = new_user(adm, 5_000_000)
    tx = pay(a, fee["ma_hp"])
    assert b.get(f"/api/v1/payments/{tx['ma_gd']}")[0] == 404
    assert b.post(f"/api/v1/payments/{tx['ma_gd']}/confirm", {"otp": "123456"})[0] == 404
    assert all(t["ma_gd"] != tx["ma_gd"] for t in b.get("/api/v1/payments")[1]["data"])
