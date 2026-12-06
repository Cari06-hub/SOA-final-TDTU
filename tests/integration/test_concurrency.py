"""Test 2 tình huống đồng thời của đề bài (chạy trên hệ thống thật, request song song qua Gateway).

1. Nhiều giao dịch đồng thời trên CÙNG MỘT TÀI KHOẢN -> không chi vượt số dư.
2. Nhiều tài khoản đồng thời thanh toán CÙNG MỘT KHOẢN HỌC PHÍ -> chỉ thành công 1 lần.
Thêm: xác nhận trùng 1 giao dịch, tạo trùng với cùng Idempotency-Key.
"""
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor

from helpers import balance, create_payment, fee_status, new_fee, new_user, otp_for


def run_parallel(fns):
    """Chạy các hàm cùng lúc (barrier để mọi thread bắn request gần như đồng thời)."""
    barrier = threading.Barrier(len(fns))

    def wrap(fn):
        barrier.wait()
        return fn()

    with ThreadPoolExecutor(max_workers=len(fns)) as pool:
        return list(pool.map(wrap, fns))


def test_same_account_many_concurrent_payments_never_overspends(adm):
    """Tài khoản có 30tr, xác nhận đồng thời 6 giao dịch x 10tr -> đúng 3 thành công, số dư = 0."""
    api, _ = new_user(adm, 30_000_000)
    fees = [new_fee(adm, 10_000_000) for _ in range(6)]
    txs = []
    for f in fees:  # khởi tạo (mỗi giao dịch đều qua được kiểm tra số dư lúc tạo)
        status, body = create_payment(api, f["ma_hp"])
        assert status == 201, body
        txs.append(body["data"]["ma_gd"])
    otps = {gd: otp_for(gd) for gd in txs}

    results = run_parallel([lambda gd=gd: api.post(f"/api/v1/payments/{gd}/confirm", {"otp": otps[gd]}) for gd in txs])

    ok = [r for r in results if r[0] == 200]
    rejected = [r for r in results if r[0] != 200]
    assert len(ok) == 3, results
    assert all(r[1]["error"]["code"] == "INSUFFICIENT_BALANCE" for r in rejected), rejected
    assert balance(api) == 0
    statuses = [fee_status(adm, f["ma_hp"]) for f in fees]
    assert statuses.count("DA_THANH_TOAN") == 3
    assert statuses.count("CHUA_THANH_TOAN") == 3         # giao dịch thất bại đã nhả giữ chỗ
    _, ledger = api.get("/api/v1/users/me/balance-history", expect=200)
    assert sum(x["so_tien"] for x in ledger["data"] if x["loai"] == "DEBIT") == 30_000_000


def test_many_accounts_pay_same_fee_only_one_succeeds(adm):
    """8 tài khoản cùng lúc thanh toán 1 khoản học phí -> chỉ 1 người giữ được, chỉ 1 người bị trừ tiền."""
    fee = new_fee(adm, 5_000_000)
    payers = [new_user(adm, 10_000_000)[0] for _ in range(8)]

    created = run_parallel([lambda p=p: create_payment(p, fee["ma_hp"]) for p in payers])

    winners = [(p, r) for p, r in zip(payers, created) if r[0] == 201]
    losers = [r for r in created if r[0] != 201]
    assert len(winners) == 1, created
    assert all(r[0] == 409 and r[1]["error"]["code"] == "FEE_LOCKED" for r in losers), losers

    winner, (_, body) = winners[0]
    gd = body["data"]["ma_gd"]
    winner.post(f"/api/v1/payments/{gd}/confirm", {"otp": otp_for(gd)}, expect=200)
    assert fee_status(adm, fee["ma_hp"]) == "DA_THANH_TOAN"
    balances = sorted(balance(p) for p in payers)
    assert balances == [5_000_000] + [10_000_000] * 7


def test_many_accounts_confirm_race_after_hold_expired(adm):
    """Hai người đều đã có giao dịch (người 1 hủy, người 2 tạo mới) rồi cùng xác nhận -> học phí chỉ gạch 1 lần."""
    fee = new_fee(adm, 2_000_000)
    a, _ = new_user(adm, 5_000_000)
    b, _ = new_user(adm, 5_000_000)
    _, ba = create_payment(a, fee["ma_hp"])
    gd_a = ba["data"]["ma_gd"]
    otp_a = otp_for(gd_a)
    a.post(f"/api/v1/payments/{gd_a}/cancel", expect=200)     # A nhả chỗ
    _, bb = create_payment(b, fee["ma_hp"])
    gd_b = bb["data"]["ma_gd"]
    otp_b = otp_for(gd_b)

    ra, rb = run_parallel([lambda: a.post(f"/api/v1/payments/{gd_a}/confirm", {"otp": otp_a}),
                           lambda: b.post(f"/api/v1/payments/{gd_b}/confirm", {"otp": otp_b})])
    assert ra[0] == 409 and rb[0] == 200
    assert balance(a) == 5_000_000 and balance(b) == 3_000_000


def test_double_submit_confirm_debits_once(adm):
    """10 request xác nhận cùng 1 giao dịch gửi đồng thời -> chỉ trừ tiền 1 lần."""
    fee = new_fee(adm, 3_000_000)
    api, _ = new_user(adm, 10_000_000)
    _, body = create_payment(api, fee["ma_hp"])
    gd = body["data"]["ma_gd"]
    code = otp_for(gd)

    results = run_parallel([lambda: api.post(f"/api/v1/payments/{gd}/confirm", {"otp": code}) for _ in range(10)])

    assert any(r[0] == 200 for r in results)
    assert all(r[0] in (200, 409) for r in results), results
    assert balance(api) == 7_000_000
    _, ledger = api.get("/api/v1/users/me/balance-history", expect=200)
    assert [x["loai"] for x in ledger["data"]] == ["DEBIT"]


def test_concurrent_create_with_same_idempotency_key(adm):
    fee = new_fee(adm, 1_000_000)
    api, _ = new_user(adm, 5_000_000)
    key = str(uuid.uuid4())
    results = run_parallel([lambda: create_payment(api, fee["ma_hp"], key) for _ in range(5)])
    ids = {r[1]["data"]["ma_gd"] for r in results if r[0] in (200, 201)}
    assert len(ids) == 1, results
