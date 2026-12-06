package vn.edu.tdtu.payment.repo;

import vn.edu.tdtu.payment.domain.Transaction;
import vn.edu.tdtu.payment.domain.TransactionEvent;
import vn.edu.tdtu.payment.domain.TransactionStatus;

import java.math.BigDecimal;
import java.time.OffsetDateTime;
import java.util.Collection;
import java.util.List;
import java.util.Optional;

/**
 * Truy cập db_payment. Mọi thay đổi trạng thái đều là "compare-and-set" (UPDATE ... WHERE trang_thai IN (...)),
 * nên khi nhiều request/thread cùng thao tác 1 giao dịch, chỉ một bên chuyển trạng thái thành công.
 */
public interface TransactionRepository {

    /** Thêm giao dịch mới. Ném DuplicateKeyException nếu trùng (nguoi_nop_id, idempotency_key). */
    void insert(Transaction t);

    Optional<Transaction> find(String maGd);

    Optional<Transaction> findByIdempotencyKey(int userId, String key);

    List<Transaction> findPendingByUserAndFee(int userId, String maHp);

    List<Transaction> findByUser(Integer userId, TransactionStatus status, int limit);

    /** Đổi trạng thái nếu trạng thái hiện tại thuộc {@code from}. Trả về true nếu thành công. */
    boolean transition(String maGd, Collection<TransactionStatus> from, TransactionStatus to, String maLoi, String lyDo);

    boolean markSuccess(String maGd, BigDecimal soDuSau);

    void setOtpExpiry(String maGd, OffsetDateTime hetHan);

    void markEmailSent(String maGd);

    List<Transaction> findPendingOtpExpiredBefore(OffsetDateTime cutoff);

    List<Transaction> findProcessingNotUpdatedSince(OffsetDateTime cutoff);

    void addEvent(String maGd, String buoc, String ketQua, String chiTiet);

    List<TransactionEvent> events(String maGd);

    class DuplicateKeyException extends RuntimeException {
        public DuplicateKeyException(Throwable cause) { super(cause); }
    }
}
