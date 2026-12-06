package vn.edu.tdtu.payment.repo;

import vn.edu.tdtu.payment.domain.Transaction;
import vn.edu.tdtu.payment.domain.TransactionEvent;
import vn.edu.tdtu.payment.domain.TransactionStatus;
import vn.edu.tdtu.payment.http.RequestContext;

import javax.sql.DataSource;
import java.math.BigDecimal;
import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.Collection;
import java.util.List;
import java.util.Optional;

/** Hiện thực JDBC: mỗi thao tác mượn 1 connection riêng từ pool (HikariCP) -> an toàn khi đa luồng. */
public class JdbcTransactionRepository implements TransactionRepository {

    private static final String COLS = "ma_gd, nguoi_nop_id, nguoi_nop_ho_ten, nguoi_nop_email, nguoi_nop_sdt, ma_hp, mssv, "
            + "ho_ten_sv, hoc_ky, so_tien, trang_thai, ma_loi, ly_do, idempotency_key, so_du_sau, otp_het_han_luc, "
            + "email_xac_nhan_da_gui, ngay_tao, ngay_cap_nhat, ngay_hoan_tat";

    private final DataSource ds;

    public JdbcTransactionRepository(DataSource ds) {
        this.ds = ds;
    }

    @FunctionalInterface
    private interface SqlWork<T> {
        T run(Connection c) throws SQLException;
    }

    private <T> T with(SqlWork<T> work) {
        try (Connection c = ds.getConnection()) {
            return work.run(c);
        } catch (SQLException e) {
            if ("23505".equals(e.getSQLState())) throw new DuplicateKeyException(e);
            throw new IllegalStateException("Lỗi cơ sở dữ liệu: " + e.getMessage(), e);
        }
    }

    private static Transaction map(ResultSet rs) throws SQLException {
        return new Transaction(
                rs.getString("ma_gd"), rs.getInt("nguoi_nop_id"), rs.getString("nguoi_nop_ho_ten"),
                rs.getString("nguoi_nop_email"), rs.getString("nguoi_nop_sdt"), rs.getString("ma_hp"),
                rs.getString("mssv"), rs.getString("ho_ten_sv"), rs.getString("hoc_ky"), rs.getBigDecimal("so_tien"),
                TransactionStatus.valueOf(rs.getString("trang_thai")), rs.getString("ma_loi"), rs.getString("ly_do"),
                rs.getString("idempotency_key"), rs.getBigDecimal("so_du_sau"),
                rs.getObject("otp_het_han_luc", OffsetDateTime.class), rs.getBoolean("email_xac_nhan_da_gui"),
                rs.getObject("ngay_tao", OffsetDateTime.class), rs.getObject("ngay_cap_nhat", OffsetDateTime.class),
                rs.getObject("ngay_hoan_tat", OffsetDateTime.class));
    }

    private static List<Transaction> list(PreparedStatement ps) throws SQLException {
        List<Transaction> out = new ArrayList<>();
        try (ResultSet rs = ps.executeQuery()) {
            while (rs.next()) out.add(map(rs));
        }
        return out;
    }

    @Override
    public void insert(Transaction t) {
        with(c -> {
            try (PreparedStatement ps = c.prepareStatement("INSERT INTO giao_dich (ma_gd, nguoi_nop_id, nguoi_nop_ho_ten, "
                    + "nguoi_nop_email, nguoi_nop_sdt, ma_hp, mssv, ho_ten_sv, hoc_ky, so_tien, trang_thai, idempotency_key) "
                    + "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)")) {
                ps.setString(1, t.maGd());
                ps.setInt(2, t.nguoiNopId());
                ps.setString(3, t.nguoiNopHoTen());
                ps.setString(4, t.nguoiNopEmail());
                ps.setString(5, t.nguoiNopSdt());
                ps.setString(6, t.maHp());
                ps.setString(7, t.mssv());
                ps.setString(8, t.hoTenSv());
                ps.setString(9, t.hocKy());
                ps.setBigDecimal(10, t.soTien());
                ps.setString(11, t.trangThai().name());
                ps.setString(12, t.idempotencyKey());
                return ps.executeUpdate();
            }
        });
    }

    @Override
    public Optional<Transaction> find(String maGd) {
        return with(c -> {
            try (PreparedStatement ps = c.prepareStatement("SELECT " + COLS + " FROM giao_dich WHERE ma_gd = ?")) {
                ps.setString(1, maGd);
                return list(ps).stream().findFirst();
            }
        });
    }

    @Override
    public Optional<Transaction> findByIdempotencyKey(int userId, String key) {
        return with(c -> {
            try (PreparedStatement ps = c.prepareStatement(
                    "SELECT " + COLS + " FROM giao_dich WHERE nguoi_nop_id = ? AND idempotency_key = ?")) {
                ps.setInt(1, userId);
                ps.setString(2, key);
                return list(ps).stream().findFirst();
            }
        });
    }

    @Override
    public List<Transaction> findPendingByUserAndFee(int userId, String maHp) {
        return with(c -> {
            try (PreparedStatement ps = c.prepareStatement("SELECT " + COLS
                    + " FROM giao_dich WHERE nguoi_nop_id = ? AND ma_hp = ? AND trang_thai = 'PENDING_OTP'")) {
                ps.setInt(1, userId);
                ps.setString(2, maHp);
                return list(ps);
            }
        });
    }

    @Override
    public List<Transaction> findByUser(Integer userId, TransactionStatus status, int limit) {
        return with(c -> {
            StringBuilder sql = new StringBuilder("SELECT " + COLS + " FROM giao_dich WHERE TRUE");
            if (userId != null) sql.append(" AND nguoi_nop_id = ?");
            if (status != null) sql.append(" AND trang_thai = ?");
            sql.append(" ORDER BY ngay_tao DESC LIMIT ?");
            try (PreparedStatement ps = c.prepareStatement(sql.toString())) {
                int i = 1;
                if (userId != null) ps.setInt(i++, userId);
                if (status != null) ps.setString(i++, status.name());
                ps.setInt(i, limit);
                return list(ps);
            }
        });
    }

    @Override
    public boolean transition(String maGd, Collection<TransactionStatus> from, TransactionStatus to, String maLoi, String lyDo) {
        return with(c -> {
            String placeholders = String.join(",", from.stream().map(s -> "?").toList());
            try (PreparedStatement ps = c.prepareStatement("UPDATE giao_dich SET trang_thai = ?, ma_loi = ?, ly_do = ?, "
                    + "ngay_cap_nhat = NOW(), ngay_hoan_tat = CASE WHEN ? THEN NOW() ELSE ngay_hoan_tat END "
                    + "WHERE ma_gd = ? AND trang_thai IN (" + placeholders + ")")) {
                int i = 1;
                ps.setString(i++, to.name());
                ps.setString(i++, maLoi);
                ps.setString(i++, lyDo == null ? null : lyDo.substring(0, Math.min(lyDo.length(), 255)));
                ps.setBoolean(i++, to.isFinal());
                ps.setString(i++, maGd);
                for (TransactionStatus s : from) ps.setString(i++, s.name());
                return ps.executeUpdate() == 1;
            }
        });
    }

    @Override
    public boolean markSuccess(String maGd, BigDecimal soDuSau) {
        return with(c -> {
            try (PreparedStatement ps = c.prepareStatement("UPDATE giao_dich SET trang_thai = 'SUCCESS', so_du_sau = ?, "
                    + "ma_loi = NULL, ly_do = NULL, ngay_cap_nhat = NOW(), ngay_hoan_tat = NOW() "
                    + "WHERE ma_gd = ? AND trang_thai = 'PROCESSING'")) {
                ps.setBigDecimal(1, soDuSau);
                ps.setString(2, maGd);
                return ps.executeUpdate() == 1;
            }
        });
    }

    @Override
    public void setOtpExpiry(String maGd, OffsetDateTime hetHan) {
        with(c -> {
            try (PreparedStatement ps = c.prepareStatement(
                    "UPDATE giao_dich SET otp_het_han_luc = ?, ngay_cap_nhat = NOW() WHERE ma_gd = ?")) {
                ps.setObject(1, hetHan);
                ps.setString(2, maGd);
                return ps.executeUpdate();
            }
        });
    }

    @Override
    public void markEmailSent(String maGd) {
        with(c -> {
            try (PreparedStatement ps = c.prepareStatement("UPDATE giao_dich SET email_xac_nhan_da_gui = TRUE WHERE ma_gd = ?")) {
                ps.setString(1, maGd);
                return ps.executeUpdate();
            }
        });
    }

    @Override
    public List<Transaction> findPendingOtpExpiredBefore(OffsetDateTime cutoff) {
        return with(c -> {
            try (PreparedStatement ps = c.prepareStatement("SELECT " + COLS + " FROM giao_dich WHERE trang_thai = 'PENDING_OTP' "
                    + "AND COALESCE(otp_het_han_luc, ngay_tao + INTERVAL '5 minutes') < ? LIMIT 100")) {
                ps.setObject(1, cutoff);
                return list(ps);
            }
        });
    }

    @Override
    public List<Transaction> findProcessingNotUpdatedSince(OffsetDateTime cutoff) {
        return with(c -> {
            try (PreparedStatement ps = c.prepareStatement("SELECT " + COLS
                    + " FROM giao_dich WHERE trang_thai = 'PROCESSING' AND ngay_cap_nhat < ? LIMIT 100")) {
                ps.setObject(1, cutoff);
                return list(ps);
            }
        });
    }

    @Override
    public void addEvent(String maGd, String buoc, String ketQua, String chiTiet) {
        with(c -> {
            try (PreparedStatement ps = c.prepareStatement(
                    "INSERT INTO su_kien_giao_dich (ma_gd, buoc, ket_qua, chi_tiet, request_id) VALUES (?,?,?,?,?)")) {
                ps.setString(1, maGd);
                ps.setString(2, buoc);
                ps.setString(3, ketQua);
                ps.setString(4, chiTiet == null ? null : chiTiet.substring(0, Math.min(chiTiet.length(), 500)));
                ps.setString(5, RequestContext.requestId());
                return ps.executeUpdate();
            }
        });
    }

    @Override
    public List<TransactionEvent> events(String maGd) {
        return with(c -> {
            try (PreparedStatement ps = c.prepareStatement("SELECT buoc, ket_qua, chi_tiet, request_id, ngay_tao "
                    + "FROM su_kien_giao_dich WHERE ma_gd = ? ORDER BY id")) {
                ps.setString(1, maGd);
                List<TransactionEvent> out = new ArrayList<>();
                try (ResultSet rs = ps.executeQuery()) {
                    while (rs.next()) {
                        out.add(new TransactionEvent(rs.getString(1), rs.getString(2), rs.getString(3), rs.getString(4),
                                rs.getObject(5, OffsetDateTime.class)));
                    }
                }
                return out;
            }
        });
    }
}
