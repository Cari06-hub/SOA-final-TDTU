"""
Script kiểm thử Concurrency & Saga - Phân hệ Đóng học phí iBanking.

Gửi các request song song qua API Gateway (http://localhost:8000) để kiểm chứng:
  - Bài toán 1: nhiều giao dịch đồng thời trên CÙNG MỘT tài khoản (chống double-spend số dư)
  - Bài toán 2: nhiều tài khoản cùng thanh toán CÙNG MỘT khoản học phí (chống double-pay)

Yêu cầu: hệ thống đang chạy (run_all.bat), Python 3.8+, psycopg2-binary
(chỉ dùng để đọc mã OTP từ db_otp thay cho việc mở email - CHỈ DÙNG KHI KIỂM THỬ).
Lưu ý: PHP built-in server mặc định xử lý tuần tự; để quan sát tranh chấp thật sự ở tầng
database, chạy Auth/Fee Service với biến môi trường PHP_CLI_SERVER_WORKERS=8 (Linux/macOS).

Chạy: python concurrency_test.py
"""
import json
import random
import threading
import time
import urllib.error
import urllib.request

import psycopg2

GATEWAY = "http://localhost:8000"
DB_OTP = dict(host="localhost", port=5432, dbname="db_otp", user="postgres", password="123456")
DB_FEE = dict(DB_OTP, dbname="db_fee")
N_THREADS = 10


# ----------------------------------------------------------------- tiện ích HTTP
def call(method, path, body=None, token=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(GATEWAY + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, {"raw": raw.decode(errors="ignore")}


def run_parallel(n, fn):
    """Chạy fn(i) trên n luồng, các luồng cùng xuất phát tại một Barrier."""
    barrier = threading.Barrier(n)
    results = [None] * n

    def worker(i):
        barrier.wait()
        results[i] = fn(i)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


def new_user(balance):
    suffix = "%06d" % random.randint(0, 999999)
    username = "test_" + suffix
    status, res = call("POST", "/api/v1/auth/users", {
        "username": username, "password": "123456", "ho_ten": "Test " + suffix,
        "sdt": "09" + suffix + "00", "email": username + "@ibanking.local",
        "so_du_kha_dung": balance})
    assert status in (200, 201), res
    _, login = call("POST", "/api/v1/auth/login", {"username": username, "password": "123456"})
    return login["data"]["id"], login["access_token"], username + "@ibanking.local"


def new_fee(admin_token, amount):
    """Tạo sinh viên + khoản học phí kiểm thử (ghi thẳng vào db_fee để độc lập với API quản trị)."""
    mssv = "5%07d" % random.randint(0, 9999999)
    ma_hp = "HP_%s_HK1" % mssv
    with psycopg2.connect(**DB_FEE) as conn, conn.cursor() as cur:
        cur.execute("INSERT INTO SinhVien (mssv, ho_ten_sv) VALUES (%s, %s)", (mssv, "SV kiểm thử " + mssv))
        cur.execute("INSERT INTO HocPhi (ma_hp, mssv, so_tien_can_thanh_toan) VALUES (%s, %s, %s)",
                    (ma_hp, mssv, amount))
    return ma_hp


def balance_of(token):
    return call("GET", "/api/v1/auth/users/me", token=token)[1]["data"]["so_du_kha_dung"]


def read_otp(ma_gd):
    with psycopg2.connect(**DB_OTP) as conn, conn.cursor() as cur:
        cur.execute("SELECT otp_code FROM PaymentOtp WHERE ma_gd = %s ORDER BY id DESC LIMIT 1", (ma_gd,))
        row = cur.fetchone()
        return row[0] if row else None


def start_payment(uid, token, email, ma_hp, amount):
    status, res = call("POST", "/api/v1/payments", {"userId": uid, "amount": amount, "ma_hp": ma_hp}, token)
    if status != 200:
        return None, (status, res)
    ma_gd = res["maGd"]
    call("POST", "/api/v1/otp/send", {"ma_gd": ma_gd, "email": email}, token)
    return ma_gd, (status, res)


def report(name, ok, detail):
    print("[%s] %s\n        %s" % ("PASS" if ok else "FAIL", name, detail))
    return ok


# ----------------------------------------------------------------- các kịch bản
def tc_con_01(admin_token):
    """Bài toán 1 (tầng dữ liệu): 10 lệnh trừ tiền song song trên cùng 1 tài khoản."""
    uid, token, _ = new_user(5_000_000)
    amount = 1_000_000                                    # 10 x 1.000.000 > 5.000.000
    res = run_parallel(N_THREADS, lambda i: call(
        "POST", "/api/v1/auth/users/%d/deduct" % uid, {"user_id": uid, "amount": amount}, token))
    ok_count = sum(1 for s, _ in res if s == 200)
    final = balance_of(token)
    return report("TC-CON-01 Trừ số dư đồng thời (10 luồng, số dư 5.000.000, mỗi lệnh 1.000.000)",
                  ok_count == 5 and final == 0,
                  "thành công=%d, từ chối=%d, số dư cuối=%s (kỳ vọng 5 / 5 / 0)"
                  % (ok_count, N_THREADS - ok_count, final))


def tc_con_02(admin_token):
    """Bài toán 2 (tầng dữ liệu): 10 lệnh gạch nợ song song trên cùng 1 học phí."""
    ma_hp = new_fee(admin_token, 1_000_000)
    res = run_parallel(N_THREADS, lambda i: call("POST", "/api/v1/fees/%s" % ma_hp, {}, admin_token))
    codes = [s for s, _ in res]
    return report("TC-CON-02 Gạch nợ đồng thời cùng một mã học phí (10 luồng)",
                  codes.count(200) == 1 and codes.count(409) == N_THREADS - 1,
                  "HTTP 200=%d, HTTP 409=%d (kỳ vọng 1 / 9)" % (codes.count(200), codes.count(409)))


def tc_con_03(admin_token):
    """Bài toán 1 (end-to-end): 1 tài khoản, 2 học phí, số dư chỉ đủ 1 khoản, xác nhận OTP song song."""
    uid, token, email = new_user(12_000_000)
    fees = [new_fee(admin_token, 10_000_000), new_fee(admin_token, 10_000_000)]
    gds = [start_payment(uid, token, email, hp, 10_000_000)[0] for hp in fees]
    otps = [read_otp(g) for g in gds]
    res = run_parallel(2, lambda i: call("POST", "/api/v1/payments/confirm",
                                         {"ma_gd": gds[i], "otp_input": otps[i]}, token))
    ok_count = sum(1 for s, _ in res if s == 200)
    final = balance_of(token)
    hist = {h["ma_gd"]: h["trang_thai"] for h in
            call("GET", "/api/v1/payments/history?user_id=%d" % uid, token=token)[1]["data"]}
    states = sorted(hist[g] for g in gds)
    return report("TC-CON-03 Hai giao dịch đồng thời của cùng một tài khoản (số dư chỉ đủ 1 khoản)",
                  ok_count == 1 and final == 2_000_000 and states == ["FAILED", "SUCCESS"],
                  "thành công=%d, số dư cuối=%s, trạng thái GD=%s (kỳ vọng 1 / 2000000 / FAILED+SUCCESS)"
                  % (ok_count, final, states))


def tc_con_04(admin_token):
    """Bài toán 2 (end-to-end): 2 tài khoản cùng khởi tạo thanh toán 1 học phí."""
    users = [new_user(20_000_000) for _ in range(2)]
    ma_hp = new_fee(admin_token, 8_000_000)
    res = run_parallel(2, lambda i: call("POST", "/api/v1/payments",
                                         {"userId": users[i][0], "amount": 8_000_000, "ma_hp": ma_hp},
                                         users[i][1]))
    winners = [i for i, (s, _) in enumerate(res) if s == 200]
    detail = "khởi tạo thành công=%d/2" % len(winners)
    ok = len(winners) == 1
    if ok:                                                   # người thắng hoàn tất bằng OTP
        w = winners[0]
        uid, token, email = users[w]
        ma_gd = res[w][1]["maGd"]
        call("POST", "/api/v1/otp/send", {"ma_gd": ma_gd, "email": email}, token)
        s, _ = call("POST", "/api/v1/payments/confirm", {"ma_gd": ma_gd, "otp_input": read_otp(ma_gd)}, token)
        loser = users[1 - w]                                 # người thua thử lại sau khi đã thanh toán
        s2, _ = call("POST", "/api/v1/payments", {"userId": loser[0], "amount": 8_000_000, "ma_hp": ma_hp},
                     loser[1])
        b_loser = balance_of(loser[1])
        ok = s == 200 and s2 == 400 and b_loser == 20_000_000
        detail += ", người thắng xác nhận OTP=HTTP %d, người thua thử lại=HTTP %d, số dư người thua=%s" \
                  % (s, s2, b_loser)
    return report("TC-CON-04 Hai tài khoản cùng thanh toán một khoản học phí", ok,
                  detail + " (kỳ vọng 1/2, 200, 400, 20000000)")


def tc_con_05(admin_token):
    """OTP chỉ dùng được một lần: gửi 5 yêu cầu xác nhận song song với cùng ma_gd + OTP."""
    uid, token, email = new_user(20_000_000)
    ma_hp = new_fee(admin_token, 5_000_000)
    ma_gd, _ = start_payment(uid, token, email, ma_hp, 5_000_000)
    otp = read_otp(ma_gd)
    res = run_parallel(5, lambda i: call("POST", "/api/v1/payments/confirm",
                                         {"ma_gd": ma_gd, "otp_input": otp}, token))
    ok_count = sum(1 for s, _ in res if s == 200)
    final = balance_of(token)
    return report("TC-CON-05 Gửi lặp 5 lần xác nhận cùng một OTP (replay)",
                  ok_count == 1 and final == 15_000_000,
                  "thành công=%d, số dư cuối=%s (kỳ vọng 1 / 15000000)" % (ok_count, final))


def tc_con_06(admin_token):
    """Saga compensation: trừ tiền thành công nhưng gạch nợ thất bại (409) -> phải hoàn tiền."""
    uid, token, email = new_user(20_000_000)
    ma_hp = new_fee(admin_token, 5_000_000)
    ma_gd, _ = start_payment(uid, token, email, ma_hp, 5_000_000)
    # Giả lập học phí bị một tiến trình khác giữ (DANG_XU_LY): isFeePaid() = false nên Payment
    # vẫn trừ tiền, nhưng UPDATE có điều kiện ở Fee Service trả 409 -> kích hoạt refund_balance
    with psycopg2.connect(**DB_FEE) as conn, conn.cursor() as cur:
        cur.execute("UPDATE HocPhi SET trang_thai_thanh_toan = 'DANG_XU_LY' WHERE ma_hp = %s", (ma_hp,))
    s, _ = call("POST", "/api/v1/payments/confirm", {"ma_gd": ma_gd, "otp_input": read_otp(ma_gd)}, token)
    final = balance_of(token)
    state = call("GET", "/api/v1/payments/history?user_id=%d" % uid, token=token)[1]["data"][0]["trang_thai"]
    return report("TC-CON-06 Giao dịch bù trừ khi bước gạch nợ thất bại (Saga compensation)",
                  s == 400 and final == 20_000_000 and state == "FAILED",
                  "HTTP=%d, số dư cuối=%s, trạng thái GD=%s (kỳ vọng 400 / 20000000 / FAILED)"
                  % (s, final, state))


if __name__ == "__main__":
    _, admin = call("POST", "/api/v1/auth/login", {"username": "admin", "password": "admin"})
    admin_token = admin["access_token"]
    started = time.time()
    results = [tc(admin_token) for tc in (tc_con_01, tc_con_02, tc_con_03, tc_con_04, tc_con_05, tc_con_06)]
    print("\nKết quả: %d/%d kịch bản đạt - %.1f giây" % (sum(results), len(results), time.time() - started))
