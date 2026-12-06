package vn.edu.tdtu.payment.service;

import vn.edu.tdtu.payment.client.Clients.Account;
import vn.edu.tdtu.payment.client.Clients.AccountClient;
import vn.edu.tdtu.payment.client.Clients.DebitResult;
import vn.edu.tdtu.payment.client.Clients.Fee;
import vn.edu.tdtu.payment.client.Clients.FeeClient;
import vn.edu.tdtu.payment.client.Clients.OtpClient;
import vn.edu.tdtu.payment.client.Clients.OtpIssued;
import vn.edu.tdtu.payment.domain.Transaction;
import vn.edu.tdtu.payment.domain.TransactionStatus;
import vn.edu.tdtu.payment.http.ApiException;
import vn.edu.tdtu.payment.http.Log;
import vn.edu.tdtu.payment.http.RequestContext;
import vn.edu.tdtu.payment.repo.TransactionRepository;
import vn.edu.tdtu.payment.repo.TransactionRepository.DuplicateKeyException;
import vn.edu.tdtu.payment.security.JwtVerifier.Principal;

import java.security.SecureRandom;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.util.EnumSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.Executor;

import static vn.edu.tdtu.payment.domain.TransactionStatus.CANCELLED;
import static vn.edu.tdtu.payment.domain.TransactionStatus.EXPIRED;
import static vn.edu.tdtu.payment.domain.TransactionStatus.FAILED;
import static vn.edu.tdtu.payment.domain.TransactionStatus.PENDING_OTP;
import static vn.edu.tdtu.payment.domain.TransactionStatus.PROCESSING;
import static vn.edu.tdtu.payment.domain.TransactionStatus.SUCCESS;

/**
 * PAYMENT SAGA ORCHESTRATOR.
 *
 * <pre>
 * Khởi tạo (POST /payments):
 *   1. Lấy học phí (Fee) + hồ sơ người nộp (Auth), kiểm tra học phí chưa thanh toán & số dư đủ
 *   2. Lưu giao dịch PENDING_OTP
 *   3. Fee.hold      — giữ chỗ khoản học phí (chỉ 1 giao dịch giữ được)       [bù trừ: Fee.release]
 *   4. Otp.issue     — sinh OTP, gửi email
 *
 * Xác nhận (POST /payments/{ma_gd}/confirm):
 *   5. PENDING_OTP -> PROCESSING (compare-and-set: chặn xác nhận trùng/đồng thời)
 *   6. Otp.verify    — OTP đúng, còn hạn, chưa dùng
 *   7. Auth.debit    — trừ tiền (khóa dòng tài khoản, idempotent theo ma_gd)   [bù trừ: Auth.refund]
 *   8. Fee.settle    — gạch nợ (chỉ giao dịch đang giữ chỗ)
 *   9. PROCESSING -> SUCCESS, gửi email xác nhận (bất đồng bộ)
 * Bất kỳ bước 7-8 thất bại -> thực hiện các bước bù trừ theo thứ tự ngược -> FAILED.
 * Nếu không chắc kết quả (lỗi mạng) và bù trừ cũng lỗi -> để PROCESSING, MaintenanceJob đối soát lại.
 * </pre>
 */
public class PaymentService {

    private static final SecureRandom RANDOM = new SecureRandom();
    private static final DateTimeFormatter ID_TIME = DateTimeFormatter.ofPattern("yyMMddHHmmss");
    private static final String ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";

    private final TransactionRepository repo;
    private final AccountClient accounts;
    private final FeeClient fees;
    private final OtpClient otp;
    private final Executor notificationExecutor;
    private final int feeHoldSeconds;

    public PaymentService(TransactionRepository repo, AccountClient accounts, FeeClient fees, OtpClient otp,
                          Executor notificationExecutor, int feeHoldSeconds) {
        this.repo = repo;
        this.accounts = accounts;
        this.fees = fees;
        this.otp = otp;
        this.notificationExecutor = notificationExecutor;
        this.feeHoldSeconds = feeHoldSeconds;
    }

    public record CreateResult(Transaction transaction, boolean replayed) {}

    static String newTransactionId() {
        StringBuilder sb = new StringBuilder("GD").append(OffsetDateTime.now(ZoneOffset.ofHours(7)).format(ID_TIME)).append('-');
        for (int i = 0; i < 6; i++) sb.append(ALPHABET.charAt(RANDOM.nextInt(ALPHABET.length())));
        return sb.toString();
    }

    /* ======================================================================= KHỞI TẠO */

    public CreateResult create(Principal user, String maHp, String idempotencyKey) {
        if (idempotencyKey != null) {
            var existing = repo.findByIdempotencyKey(user.userId(), idempotencyKey);
            if (existing.isPresent()) return new CreateResult(existing.get(), true);
        }

        Fee fee = fees.get(maHp);
        if ("DA_THANH_TOAN".equals(fee.trangThai())) {
            throw new ApiException(409, "FEE_ALREADY_PAID", "Khoản học phí này đã được thanh toán");
        }
        Account payer = accounts.get(user.userId());
        if (payer.soDu().compareTo(fee.soTien()) < 0) {
            throw new ApiException(422, "INSUFFICIENT_BALANCE", "Số dư khả dụng không đủ để thanh toán học phí",
                    Map.of("so_du_kha_dung", payer.soDu(), "so_tien_can", fee.soTien()));
        }

        // Người dùng tạo lại giao dịch cho cùng khoản học phí -> hủy giao dịch đang chờ OTP cũ của chính họ
        for (Transaction old : repo.findPendingByUserAndFee(user.userId(), maHp)) {
            closeAndRelease(old, PENDING_OTP, CANCELLED, "REPLACED", "Đã được thay thế bởi giao dịch mới");
        }

        String maGd = newTransactionId();
        Transaction t = new Transaction(maGd, user.userId(), payer.hoTen(), payer.email(), payer.sdt(), fee.maHp(),
                fee.mssv(), fee.hoTenSv(), fee.hocKy(), fee.soTien(), PENDING_OTP, null, null, idempotencyKey,
                null, null, false, OffsetDateTime.now(), OffsetDateTime.now(), null);
        try {
            repo.insert(t);
        } catch (DuplicateKeyException e) {
            // Hai request cùng Idempotency-Key đến đồng thời: trả về giao dịch đã được tạo
            return new CreateResult(repo.findByIdempotencyKey(user.userId(), idempotencyKey).orElseThrow(), true);
        }
        repo.addEvent(maGd, "CREATED", "OK", "Khởi tạo giao dịch " + vnd(fee.soTien()) + " cho " + maHp);

        try {
            fees.hold(maHp, maGd, feeHoldSeconds);
            repo.addEvent(maGd, "FEE_HOLD", "OK", "Giữ chỗ học phí trong " + feeHoldSeconds + " giây");
        } catch (ApiException e) {
            repo.addEvent(maGd, "FEE_HOLD", "FAIL", e.code() + ": " + e.getMessage());
            repo.transition(maGd, EnumSet.of(PENDING_OTP), FAILED, e.code(), e.getMessage());
            throw e;
        }

        try {
            OtpIssued issued = otp.issue(maGd, payer.email(), payer.hoTen(), fee.soTien(), fee.mssv());
            repo.setOtpExpiry(maGd, issued.hetHanLuc());
            repo.addEvent(maGd, "OTP_SENT", "OK", "Đã gửi OTP tới " + payer.email());
        } catch (ApiException e) {
            repo.addEvent(maGd, "OTP_SENT", "FAIL", e.code() + ": " + e.getMessage());
            closeAndRelease(repo.find(maGd).orElseThrow(), PENDING_OTP, FAILED, e.code(), e.getMessage());
            throw e;
        }
        Log.info("payment_created", "ma_gd", maGd, "user_id", user.userId(), "ma_hp", maHp);
        return new CreateResult(repo.find(maGd).orElseThrow(), false);
    }

    /* ======================================================================= GỬI LẠI OTP */

    public Transaction resendOtp(Principal user, String maGd) {
        Transaction t = load(user, maGd);
        if (t.trangThai() != PENDING_OTP) {
            throw new ApiException(409, "TRANSACTION_NOT_PENDING", "Giao dịch không còn ở trạng thái chờ OTP");
        }
        OtpIssued issued = otp.issue(maGd, t.nguoiNopEmail(), t.nguoiNopHoTen(), t.soTien(), t.mssv());
        fees.hold(t.maHp(), maGd, feeHoldSeconds); // gia hạn giữ chỗ theo OTP mới
        repo.setOtpExpiry(maGd, issued.hetHanLuc());
        repo.addEvent(maGd, "OTP_RESENT", "OK", "Gửi lại OTP");
        return repo.find(maGd).orElseThrow();
    }

    /* ======================================================================= HỦY */

    public Transaction cancel(Principal user, String maGd) {
        Transaction t = load(user, maGd);
        if (!closeAndRelease(t, PENDING_OTP, CANCELLED, "CANCELLED_BY_USER", "Người dùng hủy giao dịch")) {
            throw new ApiException(409, "TRANSACTION_NOT_PENDING", "Chỉ hủy được giao dịch đang chờ OTP");
        }
        return repo.find(maGd).orElseThrow();
    }

    /* ======================================================================= XÁC NHẬN OTP + THỰC THI */

    public Transaction confirm(Principal user, String maGd, String otpCode) {
        Transaction t = load(user, maGd);
        ensureConfirmable(t);

        // Compare-and-set: chỉ 1 request chuyển được PENDING_OTP -> PROCESSING (chặn double-submit)
        if (!repo.transition(maGd, EnumSet.of(PENDING_OTP), PROCESSING, null, null)) {
            ensureConfirmable(repo.find(maGd).orElseThrow());
            throw new ApiException(409, "TRANSACTION_IN_PROGRESS", "Giao dịch đang được xử lý");
        }

        try {
            otp.verify(maGd, otpCode);
            repo.addEvent(maGd, "OTP_VERIFIED", "OK", null);
        } catch (ApiException e) {
            repo.addEvent(maGd, "OTP_VERIFIED", "FAIL", e.code() + ": " + e.getMessage());
            switch (e.code()) {
                case "OTP_LOCKED" -> closeAndRelease(repo.find(maGd).orElseThrow(), PROCESSING, FAILED, e.code(), e.getMessage());
                case "OTP_EXPIRED" -> closeAndRelease(repo.find(maGd).orElseThrow(), PROCESSING, EXPIRED, e.code(), e.getMessage());
                default -> repo.transition(maGd, EnumSet.of(PROCESSING), PENDING_OTP, null, null); // cho nhập lại
            }
            throw e;
        }
        return executeSaga(repo.find(maGd).orElseThrow());
    }

    private void ensureConfirmable(Transaction t) {
        switch (t.trangThai()) {
            case PENDING_OTP -> { }
            case SUCCESS -> throw new AlreadyCompleted(t);
            case PROCESSING -> throw new ApiException(409, "TRANSACTION_IN_PROGRESS", "Giao dịch đang được xử lý");
            default -> throw new ApiException(409, "TRANSACTION_CLOSED",
                    "Giao dịch đã kết thúc (" + t.trangThai() + ")" + (t.lyDo() != null ? ": " + t.lyDo() : ""),
                    Map.of("trang_thai", t.trangThai().name(), "ma_loi", String.valueOf(t.maLoi())));
        }
    }

    /** Xác nhận lại 1 giao dịch đã SUCCESS -> trả kết quả cũ (idempotent), không thực hiện lại. */
    public static final class AlreadyCompleted extends RuntimeException {
        public final Transaction transaction;

        AlreadyCompleted(Transaction t) {
            super("already completed", null, false, false);
            this.transaction = t;
        }
    }

    private Transaction executeSaga(Transaction t) {
        String maGd = t.maGd();

        // Bước 7: trừ tiền
        DebitResult debit;
        try {
            debit = accounts.debit(t.nguoiNopId(), maGd, t.soTien());
            repo.addEvent(maGd, "DEBIT", "OK", "Trừ " + vnd(t.soTien()) + ", số dư còn " + vnd(debit.soDuSau()));
        } catch (ApiException e) {
            repo.addEvent(maGd, "DEBIT", "FAIL", e.code() + ": " + e.getMessage());
            // Lỗi mạng: không biết đã trừ hay chưa -> refund (idempotent, không có bút toán thì bỏ qua)
            compensate(t, e.isTransport(), e);
            throw e;
        }

        // Bước 8: gạch nợ
        try {
            fees.settle(t.maHp(), maGd);
            repo.addEvent(maGd, "FEE_SETTLED", "OK", "Gạch nợ " + t.maHp());
        } catch (ApiException e) {
            repo.addEvent(maGd, "FEE_SETTLED", "FAIL", e.code() + ": " + e.getMessage());
            if (e.isTransport() && settledBy(t)) {
                repo.addEvent(maGd, "FEE_SETTLED", "OK", "Đối soát: học phí đã được gạch nợ bởi giao dịch này");
            } else {
                compensate(t, true, e);
                throw e;
            }
        }

        // Bước 9: hoàn tất
        repo.markSuccess(maGd, debit.soDuSau());
        repo.addEvent(maGd, "COMPLETED", "OK", "Giao dịch thành công");
        Log.info("payment_success", "ma_gd", maGd, "user_id", t.nguoiNopId(), "ma_hp", t.maHp(), "amount", t.soTien());
        Transaction done = repo.find(maGd).orElseThrow();
        sendConfirmationAsync(done);
        return done;
    }

    /** Các bước bù trừ theo thứ tự ngược: hoàn tiền (nếu cần) -> nhả giữ chỗ học phí -> FAILED. */
    private void compensate(Transaction t, boolean refund, ApiException cause) {
        String maGd = t.maGd();
        try {
            if (refund) {
                accounts.refund(t.nguoiNopId(), maGd);
                repo.addEvent(maGd, "COMPENSATE_REFUND", "OK", "Hoàn tiền (nếu đã trừ)");
            }
            fees.release(t.maHp(), maGd);
            repo.addEvent(maGd, "COMPENSATE_RELEASE", "OK", "Nhả giữ chỗ học phí");
            repo.transition(maGd, EnumSet.of(PROCESSING), FAILED, cause.code(), cause.getMessage());
        } catch (ApiException e) {
            // Không bù trừ được ngay -> giữ PROCESSING để MaintenanceJob đối soát lại sau
            repo.addEvent(maGd, "COMPENSATE", "FAIL", e.code() + ": " + e.getMessage() + " -> chờ đối soát tự động");
            Log.error("compensation_failed", "ma_gd", maGd, "error", e.getMessage());
            throw new ApiException(502, "TRANSACTION_PENDING_RECONCILIATION",
                    "Giao dịch đang được đối soát, kết quả sẽ được cập nhật trong lịch sử giao dịch");
        }
    }

    private boolean settledBy(Transaction t) {
        try {
            Fee f = fees.get(t.maHp());
            return "DA_THANH_TOAN".equals(f.trangThai()) && t.maGd().equals(f.maGdThanhToan());
        } catch (ApiException e) {
            return false;
        }
    }

    private void sendConfirmationAsync(Transaction t) {
        String requestId = RequestContext.requestId();
        notificationExecutor.execute(() -> {
            RequestContext.set(requestId);
            try {
                Map<String, Object> p = new LinkedHashMap<>();
                p.put("ma_gd", t.maGd());
                p.put("email", t.nguoiNopEmail());
                p.put("ho_ten", t.nguoiNopHoTen());
                p.put("mssv", t.mssv());
                p.put("ho_ten_sv", t.hoTenSv());
                p.put("hoc_ky", t.hocKy());
                p.put("so_tien", t.soTien());
                p.put("so_du_sau", t.soDuSau());
                p.put("thoi_gian", (t.ngayHoanTat() != null ? t.ngayHoanTat() : OffsetDateTime.now())
                        .atZoneSameInstant(ZoneOffset.ofHours(7)).format(DateTimeFormatter.ofPattern("HH:mm:ss dd/MM/yyyy")));
                otp.notifyPaymentSuccess(p);
                repo.markEmailSent(t.maGd());
                repo.addEvent(t.maGd(), "EMAIL_CONFIRMATION", "OK", "Đã gửi email xác nhận");
            } catch (RuntimeException e) {
                repo.addEvent(t.maGd(), "EMAIL_CONFIRMATION", "FAIL", e.getMessage());
            } finally {
                RequestContext.clear();
            }
        });
    }

    /* ======================================================================= ĐỐI SOÁT (job nền) */

    /** Giao dịch chờ OTP quá hạn -> EXPIRED + nhả giữ chỗ. */
    public int expirePending(OffsetDateTime cutoff) {
        int n = 0;
        for (Transaction t : repo.findPendingOtpExpiredBefore(cutoff)) {
            if (closeAndRelease(t, PENDING_OTP, EXPIRED, "OTP_EXPIRED", "Quá thời hạn xác thực OTP")) n++;
        }
        return n;
    }

    /** Giao dịch kẹt ở PROCESSING (crash / lỗi mạng) -> đối soát với Fee & Auth để kết thúc đúng. */
    public int reconcileStuck(OffsetDateTime cutoff) {
        int n = 0;
        for (Transaction t : repo.findProcessingNotUpdatedSince(cutoff)) {
            try {
                if (settledBy(t)) {
                    repo.markSuccess(t.maGd(), null);
                    repo.addEvent(t.maGd(), "RECONCILE", "OK", "Học phí đã gạch nợ -> SUCCESS");
                } else {
                    accounts.refund(t.nguoiNopId(), t.maGd());
                    fees.release(t.maHp(), t.maGd());
                    repo.transition(t.maGd(), EnumSet.of(PROCESSING), FAILED, "RECONCILED", "Đối soát: đã hoàn tiền");
                    repo.addEvent(t.maGd(), "RECONCILE", "OK", "Hoàn tiền + nhả giữ chỗ -> FAILED");
                }
                n++;
            } catch (ApiException e) {
                Log.warn("reconcile_retry_later", "ma_gd", t.maGd(), "error", e.getMessage());
            }
        }
        return n;
    }

    /* ======================================================================= TRUY VẤN */

    public Transaction get(Principal user, String maGd) {
        return load(user, maGd);
    }

    public List<Transaction> history(Principal user, Integer userIdFilter, TransactionStatus status, int limit) {
        Integer userId = user.isAdmin() ? userIdFilter : Integer.valueOf(user.userId());
        return repo.findByUser(userId, status, Math.max(1, Math.min(limit, 200)));
    }

    /* ======================================================================= helpers */

    static String vnd(java.math.BigDecimal amount) {
        if (amount == null) return "—";
        return String.format(java.util.Locale.US, "%,d", amount.setScale(0, java.math.RoundingMode.HALF_UP).longValue())
                .replace(',', '.') + " ₫";
    }

    private Transaction load(Principal user, String maGd) {
        if (maGd == null || !maGd.matches("[A-Za-z0-9\\-]{4,40}")) {
            throw new ApiException(400, "INVALID_TRANSACTION_ID", "Mã giao dịch không hợp lệ");
        }
        Transaction t = repo.find(maGd)
                .orElseThrow(() -> new ApiException(404, "TRANSACTION_NOT_FOUND", "Không tìm thấy giao dịch"));
        if (t.nguoiNopId() != user.userId() && !user.isAdmin()) {
            // Không tiết lộ sự tồn tại giao dịch của người khác
            throw new ApiException(404, "TRANSACTION_NOT_FOUND", "Không tìm thấy giao dịch");
        }
        return t;
    }

    /** Đóng giao dịch (compare-and-set từ trạng thái {@code from}) và nhả giữ chỗ học phí. false nếu trạng thái đã đổi. */
    private boolean closeAndRelease(Transaction t, TransactionStatus from, TransactionStatus to, String code, String reason) {
        if (!repo.transition(t.maGd(), EnumSet.of(from), to, code, reason)) return false;
        repo.addEvent(t.maGd(), to.name(), "INFO", reason);
        try {
            fees.release(t.maHp(), t.maGd());
        } catch (ApiException e) {
            // Giữ chỗ có hạn: nếu nhả thất bại, hold sẽ tự hết hiệu lực khi quá giu_cho_den
            Log.warn("release_failed", "ma_gd", t.maGd(), "error", e.getMessage());
        }
        return true;
    }
}
