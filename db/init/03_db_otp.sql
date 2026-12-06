-- =====================================================================
-- OTP / NOTIFICATION SERVICE — db_otp : mã OTP & nhật ký email
-- =====================================================================
\connect db_otp
SET client_encoding = 'UTF8';

DROP TABLE IF EXISTS nhat_ky_email;
DROP TABLE IF EXISTS ma_otp;

-- OTP chỉ lưu dạng băm (SHA-256 + pepper), không lưu mã gốc.
-- Trạng thái: ACTIVE -> USED | EXPIRED | REVOKED (bị thay bởi OTP mới) | LOCKED (sai quá số lần)
CREATE TABLE ma_otp (
    id              BIGSERIAL       PRIMARY KEY,
    ma_gd           VARCHAR(40)     NOT NULL,
    email           VARCHAR(100)    NOT NULL,
    otp_hash        CHAR(64)        NOT NULL,
    trang_thai      VARCHAR(10)     NOT NULL DEFAULT 'ACTIVE',
    so_lan_sai      SMALLINT        NOT NULL DEFAULT 0,
    so_lan_sai_toi_da SMALLINT      NOT NULL DEFAULT 5,
    het_han_luc     TIMESTAMPTZ     NOT NULL,
    ngay_tao        TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    ngay_su_dung    TIMESTAMPTZ,
    CONSTRAINT chk_trang_thai_otp CHECK (trang_thai IN ('ACTIVE', 'USED', 'EXPIRED', 'REVOKED', 'LOCKED')),
    CONSTRAINT chk_han_otp CHECK (het_han_luc > ngay_tao AND het_han_luc <= ngay_tao + INTERVAL '5 minutes'),
    CONSTRAINT chk_so_lan_sai CHECK (so_lan_sai >= 0 AND so_lan_sai <= so_lan_sai_toi_da)
);
-- Mỗi giao dịch chỉ có tối đa 1 OTP đang hiệu lực
CREATE UNIQUE INDEX ux_otp_active_ma_gd ON ma_otp(ma_gd) WHERE trang_thai = 'ACTIVE';
-- Không có 2 OTP trùng nhau cùng đang hiệu lực (của các giao dịch khác nhau)
CREATE UNIQUE INDEX ux_otp_active_hash ON ma_otp(otp_hash) WHERE trang_thai = 'ACTIVE';
CREATE INDEX idx_otp_ma_gd ON ma_otp(ma_gd, ngay_tao DESC);

CREATE TABLE nhat_ky_email (
    id              BIGSERIAL       PRIMARY KEY,
    loai            VARCHAR(20)     NOT NULL,
    ma_gd           VARCHAR(40),
    nguoi_nhan      VARCHAR(100)    NOT NULL,
    tieu_de         VARCHAR(255)    NOT NULL,
    trang_thai      VARCHAR(10)     NOT NULL,
    loi             TEXT,
    ngay_tao        TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_loai_email CHECK (loai IN ('OTP', 'PAYMENT_SUCCESS')),
    CONSTRAINT chk_trang_thai_email CHECK (trang_thai IN ('SENT', 'FAILED'))
);
CREATE INDEX idx_email_ma_gd ON nhat_ky_email(ma_gd);
