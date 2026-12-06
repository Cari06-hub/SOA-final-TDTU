package vn.edu.tdtu.payment.domain;

import java.math.BigDecimal;
import java.time.OffsetDateTime;

/** Bản ghi giao dịch (bất biến). Thông tin người nộp & sinh viên là snapshot tại thời điểm tạo. */
public record Transaction(
        String maGd,
        int nguoiNopId,
        String nguoiNopHoTen,
        String nguoiNopEmail,
        String nguoiNopSdt,
        String maHp,
        String mssv,
        String hoTenSv,
        String hocKy,
        BigDecimal soTien,
        TransactionStatus trangThai,
        String maLoi,
        String lyDo,
        String idempotencyKey,
        BigDecimal soDuSau,
        OffsetDateTime otpHetHanLuc,
        boolean emailXacNhanDaGui,
        OffsetDateTime ngayTao,
        OffsetDateTime ngayCapNhat,
        OffsetDateTime ngayHoanTat) {

    public Transaction withStatus(TransactionStatus s, String code, String reason) {
        return new Transaction(maGd, nguoiNopId, nguoiNopHoTen, nguoiNopEmail, nguoiNopSdt, maHp, mssv, hoTenSv, hocKy,
                soTien, s, code, reason, idempotencyKey, soDuSau, otpHetHanLuc, emailXacNhanDaGui, ngayTao,
                OffsetDateTime.now(), s.isFinal() ? OffsetDateTime.now() : ngayHoanTat);
    }
}
