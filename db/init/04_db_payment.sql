-- =====================================================================
-- PAYMENT SERVICE — db_payment : giao dịch & nhật ký các bước Saga
-- =====================================================================
\connect db_payment
SET client_encoding = 'UTF8';

DROP TABLE IF EXISTS su_kien_giao_dich;
DROP TABLE IF EXISTS giao_dich;

-- Vòng đời giao dịch:
--   PENDING_OTP --(OTP đúng)--> PROCESSING --> SUCCESS
--                                         \--> FAILED (đã bù trừ)
--   PENDING_OTP --(hết 5 phút)--> EXPIRED ; --(người dùng hủy / OTP khóa)--> CANCELLED / FAILED
CREATE TABLE giao_dich (
    ma_gd               VARCHAR(40)     PRIMARY KEY,
    nguoi_nop_id        INTEGER         NOT NULL,          -- tham chiếu logic tới db_auth.tai_khoan.id
    nguoi_nop_ho_ten    VARCHAR(100)    NOT NULL,          -- snapshot tại thời điểm giao dịch
    nguoi_nop_email     VARCHAR(100)    NOT NULL,
    nguoi_nop_sdt       VARCHAR(15)     NOT NULL,
    ma_hp               VARCHAR(40)     NOT NULL,          -- tham chiếu logic tới db_fee.hoc_phi.ma_hp
    mssv                VARCHAR(10)     NOT NULL,
    ho_ten_sv           VARCHAR(100)    NOT NULL,
    hoc_ky              VARCHAR(20)     NOT NULL,
    so_tien             NUMERIC(15,2)   NOT NULL,
    trang_thai          VARCHAR(15)     NOT NULL DEFAULT 'PENDING_OTP',
    ma_loi              VARCHAR(40),
    ly_do               VARCHAR(255),
    idempotency_key     VARCHAR(64),
    so_du_sau           NUMERIC(15,2),
    otp_het_han_luc     TIMESTAMPTZ,
    email_xac_nhan_da_gui BOOLEAN       NOT NULL DEFAULT FALSE,
    ngay_tao            TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    ngay_cap_nhat       TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    ngay_hoan_tat       TIMESTAMPTZ,
    CONSTRAINT chk_so_tien_gd CHECK (so_tien > 0),
    CONSTRAINT chk_trang_thai_gd CHECK (trang_thai IN ('PENDING_OTP', 'PROCESSING', 'SUCCESS', 'FAILED', 'EXPIRED', 'CANCELLED')),
    CONSTRAINT ux_gd_idempotency UNIQUE (nguoi_nop_id, idempotency_key)
);
CREATE INDEX idx_gd_nguoi_nop ON giao_dich(nguoi_nop_id, ngay_tao DESC);
CREATE INDEX idx_gd_trang_thai ON giao_dich(trang_thai, ngay_cap_nhat);
-- Lưới an toàn: một khoản học phí chỉ có tối đa 1 giao dịch SUCCESS
CREATE UNIQUE INDEX ux_gd_success_ma_hp ON giao_dich(ma_hp) WHERE trang_thai = 'SUCCESS';

-- Nhật ký từng bước Saga (phục vụ truy vết / tracing & giải trình khi demo)
CREATE TABLE su_kien_giao_dich (
    id              BIGSERIAL       PRIMARY KEY,
    ma_gd           VARCHAR(40)     NOT NULL REFERENCES giao_dich(ma_gd) ON DELETE CASCADE,
    buoc            VARCHAR(30)     NOT NULL,
    ket_qua         VARCHAR(10)     NOT NULL,
    chi_tiet        VARCHAR(500),
    request_id      VARCHAR(64),
    ngay_tao        TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_ket_qua_su_kien CHECK (ket_qua IN ('OK', 'FAIL', 'INFO'))
);
CREATE INDEX idx_su_kien_ma_gd ON su_kien_giao_dich(ma_gd, id);

-- Giao dịch mẫu tương ứng với khoản học phí đã thanh toán trong db_fee
INSERT INTO giao_dich (ma_gd, nguoi_nop_id, nguoi_nop_ho_ten, nguoi_nop_email, nguoi_nop_sdt, ma_hp, mssv, ho_ten_sv, hoc_ky,
                       so_tien, trang_thai, so_du_sau, email_xac_nhan_da_gui, ngay_tao, ngay_cap_nhat, ngay_hoan_tat)
VALUES ('GD-SEED-000001', 3, 'Nguyễn Huy Hoàng', 'huyhoang@ibanking.local', '0912345678', 'HP-52400116-HK1-2627', '52400116',
        'Nguyễn Huy Hoàng', 'HK1-2026-2027', 15000000, 'SUCCESS', 30000000, TRUE,
        NOW() - INTERVAL '10 days', NOW() - INTERVAL '10 days', NOW() - INTERVAL '10 days');
INSERT INTO su_kien_giao_dich (ma_gd, buoc, ket_qua, chi_tiet) VALUES ('GD-SEED-000001', 'SEED', 'INFO', 'Dữ liệu mẫu');
