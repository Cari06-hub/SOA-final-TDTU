-- =====================================================================
-- SCRIPT KHỞI TẠO CƠ SỞ DỮ LIỆU - PHÂN HỆ ĐÓNG HỌC PHÍ iBanking
-- Mô hình Database per Service: 4 database PostgreSQL độc lập
-- Chạy bằng: psql -U postgres -f schema.sql
-- =====================================================================

-- ---------------------------------------------------------------------
-- 0. Tạo 4 database (bỏ qua nếu đã tồn tại)
-- ---------------------------------------------------------------------
DROP DATABASE IF EXISTS db_auth;
DROP DATABASE IF EXISTS db_fee;
DROP DATABASE IF EXISTS db_otp;
DROP DATABASE IF EXISTS db_payment;
CREATE DATABASE db_auth    ENCODING 'UTF8' TEMPLATE template0;
CREATE DATABASE db_fee     ENCODING 'UTF8' TEMPLATE template0;
CREATE DATABASE db_otp     ENCODING 'UTF8' TEMPLATE template0;
CREATE DATABASE db_payment ENCODING 'UTF8' TEMPLATE template0;

-- ---------------------------------------------------------------------
-- 1. db_auth - Auth Service (PHP)
-- ---------------------------------------------------------------------
\connect db_auth

CREATE TABLE TaiKhoan (
    id              SERIAL        PRIMARY KEY,
    username        VARCHAR(50)   NOT NULL UNIQUE,
    password        VARCHAR(255)  NOT NULL,                 -- BCrypt hash
    ho_ten          VARCHAR(100)  NOT NULL,
    sdt             VARCHAR(15),
    email           VARCHAR(100)  UNIQUE,
    so_du_kha_dung  NUMERIC(15,2) NOT NULL DEFAULT 0.00,
    role            VARCHAR(20)   NOT NULL DEFAULT 'user',
    created_at      TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_so_du_khong_am CHECK (so_du_kha_dung >= 0),
    CONSTRAINT chk_role           CHECK (role IN ('admin', 'user'))
);

-- Tự động cập nhật updated_at mỗi khi bản ghi thay đổi
CREATE OR REPLACE FUNCTION fn_set_updated_at() RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at := CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_taikhoan_updated_at
    BEFORE UPDATE ON TaiKhoan
    FOR EACH ROW EXECUTE FUNCTION fn_set_updated_at();

-- Dữ liệu mẫu (mật khẩu: admin -> "admin", các tài khoản khác -> "123456")
INSERT INTO TaiKhoan (username, password, ho_ten, sdt, email, so_du_kha_dung, role) VALUES
('admin',     '$2y$10$WBC1GrKPkAIDmiI/LWjNPez8nXx.bXeX9X878LXKLHiMj18uivK12', 'Quản trị viên', '0909123456', 'admin@ibanking.local',     5000000000.00, 'admin'),
('nguyenvana','$2y$10$SQqip6p4w5BkqJURQRD/QeS4PUDRbjH.O7OGy/YaQpEU6iGU3bWxG', 'Nguyễn Văn A',  '0911111111', 'nguyenvana@ibanking.local',  30000000.00, 'user'),
('tranthib',  '$2y$10$SQqip6p4w5BkqJURQRD/QeS4PUDRbjH.O7OGy/YaQpEU6iGU3bWxG', 'Trần Thị B',    '0922222222', 'tranthib@ibanking.local',    10000000.00, 'user');

-- ---------------------------------------------------------------------
-- 2. db_fee - Fee Service (PHP)
-- ---------------------------------------------------------------------
\connect db_fee

CREATE TABLE SinhVien (
    mssv       VARCHAR(20)  PRIMARY KEY,
    ho_ten_sv  VARCHAR(100) NOT NULL,
    khoa       VARCHAR(100),
    nganh      VARCHAR(100),
    ngay_tao   TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_mssv_format CHECK (mssv ~ '^[0-9]{8}$')
);

CREATE TABLE HocPhi (
    ma_hp                  VARCHAR(50)   PRIMARY KEY,
    mssv                   VARCHAR(20)   NOT NULL,
    so_tien_can_thanh_toan NUMERIC(12,2) NOT NULL,
    trang_thai_thanh_toan  VARCHAR(30)   NOT NULL DEFAULT 'CHUA_THANH_TOAN',
    hoc_ky                 VARCHAR(10),
    nam_hoc                VARCHAR(10),
    ngay_cap_nhat          TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    ngay_dong              TIMESTAMP,
    CONSTRAINT fk_hocphi_sinhvien FOREIGN KEY (mssv)
        REFERENCES SinhVien(mssv) ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT chk_so_tien_duong CHECK (so_tien_can_thanh_toan > 0),
    CONSTRAINT chk_trang_thai_thanh_toan CHECK (trang_thai_thanh_toan IN
        ('CHUA_THANH_TOAN', 'DANG_XU_LY', 'DA_THANH_TOAN'))
);

CREATE INDEX idx_hocphi_mssv ON HocPhi(mssv);

-- Cập nhật ngay_cap_nhat và ghi nhận ngay_dong khi học phí chuyển sang DA_THANH_TOAN
CREATE OR REPLACE FUNCTION fn_hocphi_audit() RETURNS TRIGGER AS $$
BEGIN
    NEW.ngay_cap_nhat := CURRENT_TIMESTAMP;
    IF NEW.trang_thai_thanh_toan = 'DA_THANH_TOAN'
       AND OLD.trang_thai_thanh_toan <> 'DA_THANH_TOAN' THEN
        NEW.ngay_dong := CURRENT_TIMESTAMP;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_hocphi_audit
    BEFORE UPDATE ON HocPhi
    FOR EACH ROW EXECUTE FUNCTION fn_hocphi_audit();

INSERT INTO SinhVien (mssv, ho_ten_sv, khoa, nganh) VALUES
('52400001', 'Khưu Tuấn Anh',    'Công nghệ thông tin', 'Kỹ thuật phần mềm'),
('52400116', 'Nguyễn Huy Hoàng', 'Công nghệ thông tin', 'Khoa học máy tính'),
('52400162', 'Trương Chí Thành', 'Công nghệ thông tin', 'Mạng máy tính');

INSERT INTO HocPhi (ma_hp, mssv, so_tien_can_thanh_toan, trang_thai_thanh_toan, hoc_ky, nam_hoc) VALUES
('HP_52400001_HK1', '52400001', 12500000.00, 'CHUA_THANH_TOAN', 'HK1', '2026-2027'),
('HP_52400162_HK1', '52400162', 11200000.00, 'CHUA_THANH_TOAN', 'HK1', '2026-2027'),
('HP_52400116_HK1', '52400116', 15000000.00, 'DA_THANH_TOAN',   'HK1', '2026-2027');

-- ---------------------------------------------------------------------
-- 3. db_otp - OTP Service (Python FastAPI)
-- ---------------------------------------------------------------------
\connect db_otp

CREATE TABLE PaymentOtp (
    id                SERIAL       PRIMARY KEY,
    ma_gd             VARCHAR(50)  NOT NULL,           -- Logical FK -> db_payment.GiaoDich.ma_gd
    email             VARCHAR(100) NOT NULL,
    otp_code          CHAR(6)      NOT NULL,
    da_su_dung        BOOLEAN      NOT NULL DEFAULT FALSE,
    thoi_gian_tao     TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    thoi_gian_het_han TIMESTAMP    NOT NULL,
    CONSTRAINT chk_otp_format CHECK (otp_code ~ '^[0-9]{6}$'),
    CONSTRAINT chk_otp_het_han CHECK (thoi_gian_het_han > thoi_gian_tao)
);

-- Phục vụ kiểm tra OTP trùng với OTP đang còn hiệu lực
CREATE INDEX idx_active_otp ON PaymentOtp(otp_code, da_su_dung, thoi_gian_het_han);
-- Phục vụ tra cứu OTP mới nhất theo giao dịch
CREATE INDEX idx_payment_tx ON PaymentOtp(ma_gd, da_su_dung);

-- ---------------------------------------------------------------------
-- 4. db_payment - Payment Service (Java)
-- ---------------------------------------------------------------------
\connect db_payment

-- Sequence dùng chung cho khóa chính và cho việc sinh ma_gd (GD + nextval)
CREATE SEQUENCE giaodich_id_seq START WITH 1 INCREMENT BY 1;

CREATE TABLE GiaoDich (
    id             BIGINT       PRIMARY KEY DEFAULT nextval('giaodich_id_seq'),
    ma_gd          VARCHAR(50)  NOT NULL UNIQUE,
    user_id        INTEGER      NOT NULL,              -- Logical FK -> db_auth.TaiKhoan.id
    ma_hp          VARCHAR(50)  NOT NULL,              -- Logical FK -> db_fee.HocPhi.ma_hp
    so_tien        BIGINT       NOT NULL,
    trang_thai     VARCHAR(20)  NOT NULL DEFAULT 'PROCESSING',
    thoi_gian_tao  TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    thoi_gian_xuly TIMESTAMP,
    CONSTRAINT chk_so_tien_gd CHECK (so_tien > 0),
    CONSTRAINT chk_trang_thai_gd CHECK (trang_thai IN ('PROCESSING', 'SUCCESS', 'FAILED'))
);
ALTER SEQUENCE giaodich_id_seq OWNED BY GiaoDich.id;

CREATE INDEX idx_giaodich_user  ON GiaoDich(user_id, thoi_gian_tao DESC);
CREATE INDEX idx_giaodich_hp_tt ON GiaoDich(ma_hp, trang_thai);

-- Ghi nhận thời điểm kết thúc khi giao dịch rời trạng thái PROCESSING
CREATE OR REPLACE FUNCTION fn_giaodich_xuly() RETURNS TRIGGER AS $$
BEGIN
    IF OLD.trang_thai = 'PROCESSING' AND NEW.trang_thai <> 'PROCESSING' THEN
        NEW.thoi_gian_xuly := CURRENT_TIMESTAMP;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_giaodich_xuly
    BEFORE UPDATE ON GiaoDich
    FOR EACH ROW EXECUTE FUNCTION fn_giaodich_xuly();
