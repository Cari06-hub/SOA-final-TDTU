package vn.edu.tdtu.payment.domain;

import java.time.OffsetDateTime;

/** 1 bước trong Saga (nhật ký phục vụ truy vết). */
public record TransactionEvent(String buoc, String ketQua, String chiTiet, String requestId, OffsetDateTime ngayTao) {}
