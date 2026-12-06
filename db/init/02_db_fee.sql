-- =====================================================================
-- FEE SERVICE — db_fee : sinh viên & khoản học phí
-- =====================================================================
\connect db_fee
SET client_encoding = 'UTF8';

DROP TABLE IF EXISTS hoc_phi;
DROP TABLE IF EXISTS sinh_vien;

CREATE TABLE sinh_vien (
    mssv            VARCHAR(10)     PRIMARY KEY,
    ho_ten          VARCHAR(100)    NOT NULL,
    khoa            VARCHAR(100)    NOT NULL DEFAULT 'Công nghệ thông tin',
    ngay_tao        TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_mssv CHECK (mssv ~ '^[0-9A-Z]{8,10}$')
);

-- Trạng thái học phí:
--   CHUA_THANH_TOAN -> DANG_XU_LY (giữ chỗ bởi 1 giao dịch, có hạn) -> DA_THANH_TOAN
--   DANG_XU_LY -> CHUA_THANH_TOAN (giao dịch hủy / hết hạn / thất bại)
CREATE TABLE hoc_phi (
    ma_hp               VARCHAR(40)     PRIMARY KEY,
    mssv                VARCHAR(10)     NOT NULL REFERENCES sinh_vien(mssv) ON UPDATE CASCADE ON DELETE RESTRICT,
    hoc_ky              VARCHAR(20)     NOT NULL,
    noi_dung            VARCHAR(200)    NOT NULL DEFAULT 'Học phí',
    so_tien             NUMERIC(15,2)   NOT NULL,
    trang_thai          VARCHAR(20)     NOT NULL DEFAULT 'CHUA_THANH_TOAN',
    ma_gd_giu_cho       VARCHAR(40),            -- giao dịch đang giữ chỗ
    giu_cho_den         TIMESTAMPTZ,            -- hết hạn giữ chỗ
    ma_gd_thanh_toan    VARCHAR(40),            -- giao dịch đã gạch nợ
    ngay_thanh_toan     TIMESTAMPTZ,
    han_nop             DATE,
    ngay_tao            TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    ngay_cap_nhat       TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_so_tien_hp CHECK (so_tien > 0),
    CONSTRAINT chk_trang_thai_hp CHECK (trang_thai IN ('CHUA_THANH_TOAN', 'DANG_XU_LY', 'DA_THANH_TOAN')),
    CONSTRAINT ux_hp_mssv_hoc_ky UNIQUE (mssv, hoc_ky),
    -- Ràng buộc nhất quán giữa trạng thái và các cột liên quan
    CONSTRAINT chk_giu_cho CHECK (trang_thai <> 'DANG_XU_LY' OR (ma_gd_giu_cho IS NOT NULL AND giu_cho_den IS NOT NULL)),
    CONSTRAINT chk_da_thanh_toan CHECK (trang_thai <> 'DA_THANH_TOAN' OR ma_gd_thanh_toan IS NOT NULL)
);
CREATE INDEX idx_hoc_phi_mssv ON hoc_phi(mssv);
-- Một giao dịch chỉ gạch nợ được đúng 1 khoản học phí
CREATE UNIQUE INDEX ux_hoc_phi_ma_gd_thanh_toan ON hoc_phi(ma_gd_thanh_toan) WHERE ma_gd_thanh_toan IS NOT NULL;

INSERT INTO sinh_vien (mssv, ho_ten, khoa) VALUES
('52400001', 'Khưu Tuấn Anh',      'Công nghệ thông tin'),
('52400116', 'Nguyễn Huy Hoàng',   'Công nghệ thông tin'),
('52400162', 'Trương Chí Thành',   'Công nghệ thông tin'),
('52400200', 'Lê Minh Châu',       'Quản trị kinh doanh'),
('52400201', 'Phạm Thu Hà',        'Ngôn ngữ Anh'),
('52400202', 'Đỗ Quốc Bảo',        'Kỹ thuật phần mềm'),
('52400203', 'Võ Ngọc Mai',        'Tài chính ngân hàng'),
('52400204', 'Huỳnh Gia Huy',      'Điện - Điện tử');

INSERT INTO hoc_phi (ma_hp, mssv, hoc_ky, noi_dung, so_tien, trang_thai, ma_gd_thanh_toan, ngay_thanh_toan, han_nop) VALUES
('HP-52400001-HK1-2627', '52400001', 'HK1-2026-2027', 'Học phí học kỳ 1 năm học 2026-2027', 12500000, 'CHUA_THANH_TOAN', NULL, NULL, '2026-12-31'),
('HP-52400116-HK1-2627', '52400116', 'HK1-2026-2027', 'Học phí học kỳ 1 năm học 2026-2027', 15000000, 'DA_THANH_TOAN', 'GD-SEED-000001', NOW() - INTERVAL '10 days', '2026-12-31'),
('HP-52400162-HK1-2627', '52400162', 'HK1-2026-2027', 'Học phí học kỳ 1 năm học 2026-2027', 11200000, 'CHUA_THANH_TOAN', NULL, NULL, '2026-12-31'),
('HP-52400200-HK1-2627', '52400200', 'HK1-2026-2027', 'Học phí học kỳ 1 năm học 2026-2027', 18000000, 'CHUA_THANH_TOAN', NULL, NULL, '2026-12-31'),
('HP-52400201-HK1-2627', '52400201', 'HK1-2026-2027', 'Học phí học kỳ 1 năm học 2026-2027',  9500000, 'CHUA_THANH_TOAN', NULL, NULL, '2026-12-31'),
('HP-52400202-HK1-2627', '52400202', 'HK1-2026-2027', 'Học phí học kỳ 1 năm học 2026-2027', 21000000, 'CHUA_THANH_TOAN', NULL, NULL, '2026-12-31'),
('HP-52400203-HK1-2627', '52400203', 'HK1-2026-2027', 'Học phí học kỳ 1 năm học 2026-2027', 13500000, 'CHUA_THANH_TOAN', NULL, NULL, '2026-12-31'),
('HP-52400204-HK1-2627', '52400204', 'HK1-2026-2027', 'Học phí học kỳ 1 năm học 2026-2027',  8000000, 'CHUA_THANH_TOAN', NULL, NULL, '2026-12-31'),
('HP-52400204-HK2-2526', '52400204', 'HK2-2025-2026', 'Học phí học kỳ 2 năm học 2025-2026',  7500000, 'CHUA_THANH_TOAN', NULL, NULL, '2026-06-30');
