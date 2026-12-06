"""DEMO 2 tình huống đồng thời của đề bài — chạy khi hệ thống đang chạy (Docker hoặc local).

    python scripts/demo_concurrency.py

In ra kết quả dễ đọc để trình bày khi bảo vệ. (Phiên bản kiểm thử tự động: tests/integration/test_concurrency.py)
"""
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tests", "integration"))
from helpers import admin, balance, create_payment, fee_status, new_fee, new_user, otp_for  # noqa: E402


def vnd(x):
    return f"{x:,.0f}".replace(",", ".") + " ₫"


def parallel(fns):
    barrier = threading.Barrier(len(fns))
    with ThreadPoolExecutor(len(fns)) as pool:
        return list(pool.map(lambda f: (barrier.wait(), f())[1], fns))


def scenario_1(adm):
    print("\n=== TÌNH HUỐNG 1: nhiều giao dịch đồng thời trên CÙNG MỘT TÀI KHOẢN ===")
    api, user = new_user(adm, 30_000_000)
    fees = [new_fee(adm, 10_000_000) for _ in range(6)]
    print(f"Tài khoản {user['username']} có {vnd(30_000_000)}. Tạo 6 giao dịch, mỗi giao dịch {vnd(10_000_000)}.")
    gds = [create_payment(api, f["ma_hp"])[1]["data"]["ma_gd"] for f in fees]
    otps = {gd: otp_for(gd) for gd in gds}
    print("Gửi ĐỒNG THỜI 6 request xác nhận OTP ...")
    t = time.perf_counter()
    res = parallel([lambda gd=gd: api.post(f"/api/v1/payments/{gd}/confirm", {"otp": otps[gd]}) for gd in gds])
    for gd, (status, body) in zip(gds, res):
        print(f"  {gd}: HTTP {status} -> {body['data']['trang_thai'] if status == 200 else body['error']['code']}")
    ok = sum(1 for s, _ in res if s == 200)
    print(f"Kết quả: {ok} thành công / {6 - ok} bị từ chối trong {time.perf_counter() - t:.2f}s")
    print(f"Số dư cuối: {vnd(balance(api))} (không âm, không chi vượt số dư)")
    print("Trạng thái học phí:", [fee_status(adm, f['ma_hp']) for f in fees])


def scenario_2(adm):
    print("\n=== TÌNH HUỐNG 2: nhiều tài khoản đồng thời thanh toán CÙNG MỘT KHOẢN HỌC PHÍ ===")
    fee = new_fee(adm, 5_000_000)
    payers = [new_user(adm, 10_000_000) for _ in range(8)]
    print(f"Học phí {fee['ma_hp']} ({vnd(5_000_000)}). 8 tài khoản cùng bấm thanh toán ...")
    res = parallel([lambda p=p: create_payment(p[0], fee["ma_hp"]) for p in payers])
    winner = None
    for (api, u), (status, body) in zip(payers, res):
        print(f"  {u['username']}: HTTP {status} -> {'giữ chỗ thành công, OTP đã gửi' if status == 201 else body['error']['code']}")
        if status == 201:
            winner = (api, body["data"]["ma_gd"])
    api, gd = winner
    _, body = api.post(f"/api/v1/payments/{gd}/confirm", {"otp": otp_for(gd)})
    print(f"Người giữ chỗ xác nhận OTP -> {body['data']['trang_thai']}")
    print(f"Học phí: {fee_status(adm, fee['ma_hp'])}; số người bị trừ tiền: "
          f"{sum(1 for a, _ in payers if balance(a) < 10_000_000)}")


if __name__ == "__main__":
    adm = admin()
    scenario_1(adm)
    scenario_2(adm)
