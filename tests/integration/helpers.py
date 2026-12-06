"""Tiện ích dùng chung cho test tích hợp / concurrency và script demo.

Mọi request đi qua API Gateway như người dùng thật. OTP được đọc từ hộp thư dev
(Mailpit trong Docker, hoặc tools/mail_sink.py khi chạy local) qua API /api/v1/messages.
"""
import os
import re
import secrets
import time
import uuid

import requests

BASE_URL = os.getenv("BASE_URL", "http://localhost:8000")
MAIL_API = os.getenv("MAIL_API", "http://localhost:8025")
ADMIN_USER = os.getenv("ADMIN_USER", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")


class Api:
    def __init__(self, token: str | None = None):
        self.s = requests.Session()
        self.token = token

    def call(self, method: str, path: str, json=None, headers=None, expect=None):
        h = dict(headers or {})
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        r = self.s.request(method, BASE_URL + path, json=json, headers=h, timeout=60)
        body = r.json() if r.content else {}
        if expect is not None:
            assert r.status_code == expect, f"{method} {path} -> {r.status_code} {body}"
        return r.status_code, body

    def get(self, path, **kw):
        return self.call("GET", path, **kw)

    def post(self, path, json=None, **kw):
        return self.call("POST", path, json=json, **kw)


def login(username: str, password: str) -> Api:
    _, body = Api().post("/api/v1/auth/login", {"username": username, "password": password}, expect=200)
    return Api(body["data"]["access_token"])


def admin() -> Api:
    return login(ADMIN_USER, ADMIN_PASSWORD)


def uid(n: int = 6) -> str:
    return secrets.token_hex(n // 2 + 1)[:n]


def new_user(adm: Api, balance: int) -> tuple[Api, dict]:
    """Tạo tài khoản mới với số dư cho trước, trả về (client đã đăng nhập, thông tin user)."""
    name = "t_" + uid(8)
    _, body = adm.post("/api/v1/users", {
        "username": name, "password": "secret123", "ho_ten": f"Test {name}",
        "sdt": "09" + str(secrets.randbelow(10 ** 8)).zfill(8), "email": f"{name}@test.local",
        "so_du_kha_dung": balance,
    }, expect=201)
    return login(name, "secret123"), body["data"]


def new_fee(adm: Api, amount: int) -> dict:
    """Tạo sinh viên mới + 1 khoản học phí, trả về thông tin học phí."""
    mssv = "T" + str(secrets.randbelow(10 ** 7)).zfill(7)
    adm.post("/api/v1/students", {"mssv": mssv, "ho_ten": f"Sinh viên {mssv}"}, expect=201)
    _, body = adm.post("/api/v1/fees", {"mssv": mssv, "hoc_ky": "HK1-2026-2027", "so_tien": amount}, expect=201)
    return body["data"]


def fee_status(adm: Api, ma_hp: str) -> str:
    _, body = adm.get(f"/api/v1/fees/{ma_hp}", expect=200)
    return body["data"]["trang_thai"]


def balance(api: Api) -> float:
    return api.get("/api/v1/users/me", expect=200)[1]["data"]["so_du_kha_dung"]


def otp_for(ma_gd: str, timeout: float = 15) -> str:
    """Đọc mã OTP mới nhất của giao dịch từ hộp thư dev."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        msgs = requests.get(f"{MAIL_API}/api/v1/messages", timeout=5).json().get("messages", [])
        for m in msgs:  # mới nhất trước
            if ma_gd in m["Subject"] and "OTP" in m["Subject"]:
                detail = requests.get(f"{MAIL_API}/api/v1/message/{m['ID']}", timeout=5).json()
                found = re.search(r"OTP của bạn là: (\d{6})", detail.get("Text", ""))
                if found:
                    return found.group(1)
        time.sleep(0.2)
    raise AssertionError(f"Không nhận được email OTP cho {ma_gd}")


def mails_for(ma_gd: str) -> list[str]:
    msgs = requests.get(f"{MAIL_API}/api/v1/messages", timeout=5).json().get("messages", [])
    return [m["Subject"] for m in msgs if ma_gd in m["Subject"]]


def create_payment(api: Api, ma_hp: str, key: str | None = None):
    headers = {"Idempotency-Key": key or str(uuid.uuid4())}
    return api.post("/api/v1/payments", {"ma_hp": ma_hp}, headers=headers)


def pay(api: Api, ma_hp: str) -> dict:
    """Luồng đầy đủ: tạo giao dịch -> lấy OTP -> xác nhận. Trả về giao dịch sau xác nhận."""
    _, body = create_payment(api, ma_hp)
    assert body["status"] == "success", body
    ma_gd = body["data"]["ma_gd"]
    _, res = api.post(f"/api/v1/payments/{ma_gd}/confirm", {"otp": otp_for(ma_gd)}, expect=200)
    return res["data"]
