package vn.edu.tdtu.payment.client;

import java.math.BigDecimal;
import java.time.OffsetDateTime;

/** Các "cổng" (port) tới service khác. Payment Service chỉ phụ thuộc interface -> dễ unit test bằng fake. */
public final class Clients {
    private Clients() {}

    public record Account(int id, String hoTen, String email, String sdt, BigDecimal soDu) {}

    public record Fee(String maHp, String mssv, String hoTenSv, String hocKy, BigDecimal soTien,
                      String trangThai, String maGdThanhToan) {}

    public record DebitResult(BigDecimal soDuSau, boolean replay) {}

    public record OtpIssued(OffsetDateTime hetHanLuc) {}

    public interface AccountClient {
        Account get(int userId);
        DebitResult debit(int userId, String maGd, BigDecimal amount);
        /** Hoàn tiền bù trừ, idempotent (không có bút toán trừ thì không làm gì). */
        void refund(int userId, String maGd);
    }

    public interface FeeClient {
        Fee get(String maHp);
        void hold(String maHp, String maGd, int ttlSeconds);
        void settle(String maHp, String maGd);
        void release(String maHp, String maGd);
    }

    public interface OtpClient {
        OtpIssued issue(String maGd, String email, String hoTen, BigDecimal soTien, String mssv);
        void verify(String maGd, String otp);
        void notifyPaymentSuccess(java.util.Map<String, Object> payload);
    }
}
