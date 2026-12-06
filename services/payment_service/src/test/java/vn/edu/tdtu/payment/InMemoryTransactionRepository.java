package vn.edu.tdtu.payment;

import vn.edu.tdtu.payment.domain.Transaction;
import vn.edu.tdtu.payment.domain.TransactionEvent;
import vn.edu.tdtu.payment.domain.TransactionStatus;
import vn.edu.tdtu.payment.repo.TransactionRepository;

import java.math.BigDecimal;
import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;

/** Repository trong bộ nhớ cho unit test; synchronized để mô phỏng tính nguyên tử của UPDATE có điều kiện. */
public class InMemoryTransactionRepository implements TransactionRepository {
    private final Map<String, Transaction> rows = new LinkedHashMap<>();
    private final List<String[]> events = new ArrayList<>();

    @Override
    public synchronized void insert(Transaction t) {
        if (t.idempotencyKey() != null && findByIdempotencyKey(t.nguoiNopId(), t.idempotencyKey()).isPresent()) {
            throw new DuplicateKeyException(null);
        }
        rows.put(t.maGd(), t);
    }

    @Override
    public synchronized Optional<Transaction> find(String maGd) {
        return Optional.ofNullable(rows.get(maGd));
    }

    @Override
    public synchronized Optional<Transaction> findByIdempotencyKey(int userId, String key) {
        return rows.values().stream().filter(t -> t.nguoiNopId() == userId && key.equals(t.idempotencyKey())).findFirst();
    }

    @Override
    public synchronized List<Transaction> findPendingByUserAndFee(int userId, String maHp) {
        return rows.values().stream().filter(t -> t.nguoiNopId() == userId && t.maHp().equals(maHp)
                && t.trangThai() == TransactionStatus.PENDING_OTP).toList();
    }

    @Override
    public synchronized List<Transaction> findByUser(Integer userId, TransactionStatus status, int limit) {
        return rows.values().stream().filter(t -> userId == null || t.nguoiNopId() == userId)
                .filter(t -> status == null || t.trangThai() == status)
                .sorted(Comparator.comparing(Transaction::ngayTao).reversed()).limit(limit).toList();
    }

    @Override
    public synchronized boolean transition(String maGd, Collection<TransactionStatus> from, TransactionStatus to, String code, String reason) {
        Transaction t = rows.get(maGd);
        if (t == null || !from.contains(t.trangThai())) return false;
        rows.put(maGd, t.withStatus(to, code, reason));
        return true;
    }

    @Override
    public synchronized boolean markSuccess(String maGd, BigDecimal soDuSau) {
        Transaction t = rows.get(maGd);
        if (t == null || t.trangThai() != TransactionStatus.PROCESSING) return false;
        Transaction s = t.withStatus(TransactionStatus.SUCCESS, null, null);
        rows.put(maGd, new Transaction(s.maGd(), s.nguoiNopId(), s.nguoiNopHoTen(), s.nguoiNopEmail(), s.nguoiNopSdt(),
                s.maHp(), s.mssv(), s.hoTenSv(), s.hocKy(), s.soTien(), s.trangThai(), null, null, s.idempotencyKey(),
                soDuSau, s.otpHetHanLuc(), s.emailXacNhanDaGui(), s.ngayTao(), s.ngayCapNhat(), s.ngayHoanTat()));
        return true;
    }

    @Override
    public synchronized void setOtpExpiry(String maGd, OffsetDateTime hetHan) {
        Transaction s = rows.get(maGd);
        rows.put(maGd, new Transaction(s.maGd(), s.nguoiNopId(), s.nguoiNopHoTen(), s.nguoiNopEmail(), s.nguoiNopSdt(),
                s.maHp(), s.mssv(), s.hoTenSv(), s.hocKy(), s.soTien(), s.trangThai(), s.maLoi(), s.lyDo(), s.idempotencyKey(),
                s.soDuSau(), hetHan, s.emailXacNhanDaGui(), s.ngayTao(), s.ngayCapNhat(), s.ngayHoanTat()));
    }

    @Override
    public synchronized void markEmailSent(String maGd) {
        Transaction s = rows.get(maGd);
        rows.put(maGd, new Transaction(s.maGd(), s.nguoiNopId(), s.nguoiNopHoTen(), s.nguoiNopEmail(), s.nguoiNopSdt(),
                s.maHp(), s.mssv(), s.hoTenSv(), s.hocKy(), s.soTien(), s.trangThai(), s.maLoi(), s.lyDo(), s.idempotencyKey(),
                s.soDuSau(), s.otpHetHanLuc(), true, s.ngayTao(), s.ngayCapNhat(), s.ngayHoanTat()));
    }

    @Override
    public synchronized List<Transaction> findPendingOtpExpiredBefore(OffsetDateTime cutoff) {
        return rows.values().stream().filter(t -> t.trangThai() == TransactionStatus.PENDING_OTP
                && t.otpHetHanLuc() != null && t.otpHetHanLuc().isBefore(cutoff)).toList();
    }

    @Override
    public synchronized List<Transaction> findProcessingNotUpdatedSince(OffsetDateTime cutoff) {
        return rows.values().stream().filter(t -> t.trangThai() == TransactionStatus.PROCESSING
                && t.ngayCapNhat().isBefore(cutoff)).toList();
    }

    @Override
    public synchronized void addEvent(String maGd, String buoc, String ketQua, String chiTiet) {
        events.add(new String[]{maGd, buoc, ketQua, chiTiet});
    }

    @Override
    public synchronized List<TransactionEvent> events(String maGd) {
        return events.stream().filter(e -> e[0].equals(maGd))
                .map(e -> new TransactionEvent(e[1], e[2], e[3], null, OffsetDateTime.now())).toList();
    }
}
