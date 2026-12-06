package vn.edu.tdtu.payment;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import vn.edu.tdtu.payment.domain.Transaction;
import vn.edu.tdtu.payment.domain.TransactionStatus;
import vn.edu.tdtu.payment.http.ApiException;
import vn.edu.tdtu.payment.security.JwtVerifier.Principal;
import vn.edu.tdtu.payment.service.PaymentService;

import java.math.BigDecimal;
import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class PaymentServiceTest {
    static final Principal ALICE = new Principal(1, "alice", "Alice", "USER");
    static final Principal BOB = new Principal(2, "bob", "Bob", "USER");
    static final String FEE = "HP-1";

    InMemoryTransactionRepository repo;
    FakeServices.Accounts accounts;
    FakeServices.Fees fees;
    FakeServices.Otp otp;
    PaymentService service;

    @BeforeEach
    void setUp() {
        repo = new InMemoryTransactionRepository();
        accounts = new FakeServices.Accounts();
        fees = new FakeServices.Fees();
        otp = new FakeServices.Otp();
        accounts.balances.put(1, BigDecimal.valueOf(10_000_000));
        accounts.balances.put(2, BigDecimal.valueOf(10_000_000));
        fees.add(FEE, 4_000_000);
        service = new PaymentService(repo, accounts, fees, otp, Runnable::run, 360);
    }

    private String create(Principal u, String fee) {
        return service.create(u, fee, null).transaction().maGd();
    }

    private Transaction tx(String maGd) {
        return repo.find(maGd).orElseThrow();
    }

    @Test
    @DisplayName("Luồng thành công: trừ tiền, gạch nợ, lưu SUCCESS, gửi email")
    void happyPath() {
        String gd = create(ALICE, FEE);
        assertEquals(TransactionStatus.PENDING_OTP, tx(gd).trangThai());
        assertEquals("DANG_XU_LY", fees.status.get(FEE));

        Transaction done = service.confirm(ALICE, gd, FakeServices.Otp.CODE);

        assertEquals(TransactionStatus.SUCCESS, done.trangThai());
        assertEquals(0, BigDecimal.valueOf(6_000_000).compareTo(accounts.balances.get(1)));
        assertEquals("DA_THANH_TOAN", fees.status.get(FEE));
        assertEquals(gd, fees.paidBy.get(FEE));
        assertEquals(1, otp.notifications.get());
        assertTrue(tx(gd).emailXacNhanDaGui());
    }

    @Test
    @DisplayName("Không đủ số dư khi khởi tạo -> 422, không giữ chỗ học phí")
    void insufficientBalanceOnCreate() {
        accounts.balances.put(1, BigDecimal.valueOf(1_000));
        ApiException e = assertThrows(ApiException.class, () -> create(ALICE, FEE));
        assertEquals("INSUFFICIENT_BALANCE", e.code());
        assertEquals("CHUA_THANH_TOAN", fees.status.get(FEE));
    }

    @Test
    @DisplayName("Học phí đã thanh toán -> 409 FEE_ALREADY_PAID")
    void feeAlreadyPaid() {
        fees.status.put(FEE, "DA_THANH_TOAN");
        assertEquals("FEE_ALREADY_PAID", assertThrows(ApiException.class, () -> create(ALICE, FEE)).code());
    }

    @Test
    @DisplayName("Người thứ 2 thanh toán cùng học phí khi đang bị giữ chỗ -> 409 FEE_LOCKED")
    void secondPayerIsRejectedWhileFeeHeld() {
        create(ALICE, FEE);
        ApiException e = assertThrows(ApiException.class, () -> create(BOB, FEE));
        assertEquals("FEE_LOCKED", e.code());
        Transaction bobTx = repo.findByUser(2, null, 10).get(0);
        assertEquals(TransactionStatus.FAILED, bobTx.trangThai());
    }

    @Test
    @DisplayName("Tạo lại giao dịch cho cùng học phí -> giao dịch chờ OTP cũ của chính mình bị hủy")
    void recreateCancelsOwnPending() {
        String first = create(ALICE, FEE);
        String second = create(ALICE, FEE);
        assertEquals(TransactionStatus.CANCELLED, tx(first).trangThai());
        assertEquals(TransactionStatus.PENDING_OTP, tx(second).trangThai());
        assertEquals(second, fees.holder.get(FEE));
    }

    @Test
    @DisplayName("Idempotency-Key: gửi lại request tạo giao dịch trả về đúng giao dịch cũ")
    void idempotentCreate() {
        var a = service.create(ALICE, FEE, "key-12345678");
        var b = service.create(ALICE, FEE, "key-12345678");
        assertFalse(a.replayed());
        assertTrue(b.replayed());
        assertEquals(a.transaction().maGd(), b.transaction().maGd());
    }

    @Test
    @DisplayName("OTP sai -> giữ PENDING_OTP để nhập lại; OTP đúng sau đó vẫn thành công")
    void wrongOtpThenRight() {
        String gd = create(ALICE, FEE);
        assertEquals("OTP_INVALID", assertThrows(ApiException.class, () -> service.confirm(ALICE, gd, "000000")).code());
        assertEquals(TransactionStatus.PENDING_OTP, tx(gd).trangThai());
        assertEquals(TransactionStatus.SUCCESS, service.confirm(ALICE, gd, FakeServices.Otp.CODE).trangThai());
    }

    @Test
    @DisplayName("Sai OTP quá số lần -> FAILED và nhả giữ chỗ học phí")
    void otpLocked() {
        String gd = create(ALICE, FEE);
        for (int i = 0; i < 2; i++) assertThrows(ApiException.class, () -> service.confirm(ALICE, gd, "000000"));
        assertEquals("OTP_LOCKED", assertThrows(ApiException.class, () -> service.confirm(ALICE, gd, "000000")).code());
        assertEquals(TransactionStatus.FAILED, tx(gd).trangThai());
        assertEquals("CHUA_THANH_TOAN", fees.status.get(FEE));
        assertEquals(0, accounts.debitCalls.get());
    }

    @Test
    @DisplayName("Số dư bị tiêu bởi giao dịch khác trước khi xác nhận -> FAILED, nhả giữ chỗ, không trừ tiền")
    void debitFailsAtConfirm() {
        String gd = create(ALICE, FEE);
        accounts.balances.put(1, BigDecimal.valueOf(100));
        assertEquals("INSUFFICIENT_BALANCE", assertThrows(ApiException.class,
                () -> service.confirm(ALICE, gd, FakeServices.Otp.CODE)).code());
        assertEquals(TransactionStatus.FAILED, tx(gd).trangThai());
        assertEquals("CHUA_THANH_TOAN", fees.status.get(FEE));
        assertEquals(0, BigDecimal.valueOf(100).compareTo(accounts.balances.get(1)));
    }

    @Test
    @DisplayName("Gạch nợ thất bại sau khi đã trừ tiền -> bù trừ: hoàn tiền + FAILED")
    void settleFailsTriggersRefund() {
        String gd = create(ALICE, FEE);
        fees.failSettle = new ApiException(409, "FEE_HOLD_LOST", "mất giữ chỗ");
        assertThrows(ApiException.class, () -> service.confirm(ALICE, gd, FakeServices.Otp.CODE));
        assertEquals(TransactionStatus.FAILED, tx(gd).trangThai());
        assertTrue(accounts.refunds.contains(gd));
        assertEquals(0, BigDecimal.valueOf(10_000_000).compareTo(accounts.balances.get(1)));
    }

    @Test
    @DisplayName("Lỗi mạng khi trừ tiền (không rõ kết quả) -> refund idempotent + FAILED")
    void debitTransportErrorCompensates() {
        String gd = create(ALICE, FEE);
        accounts.failDebit = ApiException.transport("AUTH", new RuntimeException("timeout"));
        assertThrows(ApiException.class, () -> service.confirm(ALICE, gd, FakeServices.Otp.CODE));
        assertEquals(TransactionStatus.FAILED, tx(gd).trangThai());
        assertEquals("CHUA_THANH_TOAN", fees.status.get(FEE));
    }

    @Test
    @DisplayName("Bù trừ cũng lỗi -> giữ PROCESSING; job đối soát hoàn tiền và kết thúc FAILED")
    void reconcileStuckProcessing() {
        String gd = create(ALICE, FEE);
        fees.failSettle = ApiException.transport("FEE", new RuntimeException("down"));
        accounts.failRefund = ApiException.transport("AUTH", new RuntimeException("down"));
        ApiException e = assertThrows(ApiException.class, () -> service.confirm(ALICE, gd, FakeServices.Otp.CODE));
        assertEquals("TRANSACTION_PENDING_RECONCILIATION", e.code());
        assertEquals(TransactionStatus.PROCESSING, tx(gd).trangThai());

        accounts.failRefund = null;
        assertEquals(1, service.reconcileStuck(OffsetDateTime.now().plusSeconds(1)));
        assertEquals(TransactionStatus.FAILED, tx(gd).trangThai());
        assertEquals(0, BigDecimal.valueOf(10_000_000).compareTo(accounts.balances.get(1)));
        assertEquals("CHUA_THANH_TOAN", fees.status.get(FEE));
    }

    @Test
    @DisplayName("Xác nhận lại giao dịch đã SUCCESS -> trả kết quả cũ, không trừ tiền lần 2")
    void confirmIsIdempotent() {
        String gd = create(ALICE, FEE);
        service.confirm(ALICE, gd, FakeServices.Otp.CODE);
        assertThrows(PaymentService.AlreadyCompleted.class, () -> service.confirm(ALICE, gd, FakeServices.Otp.CODE));
        assertEquals(1, accounts.debitCalls.get());
    }

    @Test
    @DisplayName("10 request xác nhận đồng thời cùng 1 giao dịch -> chỉ trừ tiền đúng 1 lần")
    void concurrentConfirmDebitsOnce() throws Exception {
        String gd = create(ALICE, FEE);
        ExecutorService pool = Executors.newFixedThreadPool(10);
        CountDownLatch start = new CountDownLatch(1);
        List<Future<String>> results = new ArrayList<>();
        for (int i = 0; i < 10; i++) {
            results.add(pool.submit(() -> {
                start.await();
                try {
                    return service.confirm(ALICE, gd, FakeServices.Otp.CODE).trangThai().name();
                } catch (ApiException e) {
                    return e.code();
                } catch (PaymentService.AlreadyCompleted e) {
                    return "ALREADY";
                }
            }));
        }
        start.countDown();
        int success = 0;
        for (Future<String> f : results) if ("SUCCESS".equals(f.get(5, TimeUnit.SECONDS))) success++;
        pool.shutdown();
        assertEquals(1, success);
        assertEquals(1, accounts.debits.size());
        assertEquals(0, BigDecimal.valueOf(6_000_000).compareTo(accounts.balances.get(1)));
    }

    @Test
    @DisplayName("Người khác không xem/xác nhận được giao dịch của mình -> 404")
    void ownershipEnforced() {
        String gd = create(ALICE, FEE);
        assertEquals("TRANSACTION_NOT_FOUND", assertThrows(ApiException.class, () -> service.get(BOB, gd)).code());
        assertEquals("TRANSACTION_NOT_FOUND", assertThrows(ApiException.class,
                () -> service.confirm(BOB, gd, FakeServices.Otp.CODE)).code());
    }

    @Test
    @DisplayName("Giao dịch chờ OTP quá hạn -> EXPIRED, nhả giữ chỗ, xác nhận sau đó bị từ chối")
    void expirePending() {
        String gd = create(ALICE, FEE);
        assertEquals(1, service.expirePending(OffsetDateTime.now().plusMinutes(6)));
        assertEquals(TransactionStatus.EXPIRED, tx(gd).trangThai());
        assertEquals("CHUA_THANH_TOAN", fees.status.get(FEE));
        assertEquals("TRANSACTION_CLOSED", assertThrows(ApiException.class,
                () -> service.confirm(ALICE, gd, FakeServices.Otp.CODE)).code());
    }

    @Test
    @DisplayName("Hủy giao dịch chờ OTP -> CANCELLED, người khác có thể thanh toán ngay")
    void cancelReleasesFee() {
        String gd = create(ALICE, FEE);
        service.cancel(ALICE, gd);
        assertEquals(TransactionStatus.CANCELLED, tx(gd).trangThai());
        String bob = create(BOB, FEE);
        assertEquals(TransactionStatus.SUCCESS, service.confirm(BOB, bob, FakeServices.Otp.CODE).trangThai());
    }

    @Test
    @DisplayName("Mã giao dịch đúng định dạng GDyyMMddHHmmss-XXXXXX")
    void transactionIdFormat() {
        String gd = create(ALICE, FEE);
        assertTrue(gd.matches("GD\\d{12}-[A-Z2-9]{6}"), gd);
    }
}
