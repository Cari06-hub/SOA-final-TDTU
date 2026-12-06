-- =====================================================================
-- AUTH SERVICE — db_auth : tài khoản người dùng & sổ cái biến động số dư
-- =====================================================================
\connect db_auth
SET client_encoding = 'UTF8';

DROP TABLE IF EXISTS bien_dong_so_du;
DROP TABLE IF EXISTS tai_khoan;

CREATE TABLE tai_khoan (
    id              SERIAL          PRIMARY KEY,
    username        VARCHAR(50)     NOT NULL UNIQUE,
    password_hash   VARCHAR(255)    NOT NULL,
    ho_ten          VARCHAR(100)    NOT NULL,
    sdt             VARCHAR(15)     NOT NULL,
    email           VARCHAR(100)    NOT NULL UNIQUE,
    so_du_kha_dung  NUMERIC(15,2)   NOT NULL DEFAULT 0,
    vai_tro         VARCHAR(10)     NOT NULL DEFAULT 'USER',
    ngay_tao        TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    ngay_cap_nhat   TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    -- Lưới an toàn cuối cùng: số dư không bao giờ âm dù code có lỗi
    CONSTRAINT chk_so_du_khong_am CHECK (so_du_kha_dung >= 0),
    CONSTRAINT chk_vai_tro CHECK (vai_tro IN ('USER', 'ADMIN')),
    CONSTRAINT chk_username CHECK (username ~ '^[A-Za-z0-9_.]{3,50}$'),
    CONSTRAINT chk_email CHECK (email ~* '^[^@\s]+@[^@\s]+\.[^@\s]+$'),
    CONSTRAINT chk_sdt CHECK (sdt ~ '^0[0-9]{9,10}$')
);

-- Sổ cái (ledger) — mỗi lần trừ/hoàn tiền ghi 1 dòng.
-- UNIQUE(ma_gd, loai) đảm bảo IDEMPOTENCY: cùng 1 giao dịch không bao giờ bị trừ (hoặc hoàn) 2 lần.
CREATE TABLE bien_dong_so_du (
    id              BIGSERIAL       PRIMARY KEY,
    tai_khoan_id    INTEGER         NOT NULL REFERENCES tai_khoan(id) ON DELETE RESTRICT,
    ma_gd           VARCHAR(40)     NOT NULL,
    loai            VARCHAR(10)     NOT NULL,
    so_tien         NUMERIC(15,2)   NOT NULL,
    so_du_truoc     NUMERIC(15,2)   NOT NULL,
    so_du_sau       NUMERIC(15,2)   NOT NULL,
    ngay_tao        TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_loai_bien_dong CHECK (loai IN ('DEBIT', 'REFUND')),
    CONSTRAINT chk_so_tien_bien_dong CHECK (so_tien > 0),
    CONSTRAINT ux_bien_dong_ma_gd_loai UNIQUE (ma_gd, loai)
);
CREATE INDEX idx_bien_dong_tai_khoan ON bien_dong_so_du(tai_khoan_id, ngay_tao DESC);

-- Dữ liệu mẫu. Mật khẩu: admin -> admin123, các tài khoản khác -> 123456
INSERT INTO tai_khoan (username, password_hash, ho_ten, sdt, email, so_du_kha_dung, vai_tro) VALUES
('admin',     '$2y$10$BxC0y4m0LP/xDdyTd0HUleTVDCyjgedkbKh/yof1T41uoR6k0T2FG', 'Quản trị viên',     '0909000000', 'admin@ibanking.local',     100000000, 'ADMIN'),
('tuananh',   '$2y$10$kJeOzfaA43BDW0qk2dfhquJ5X4RAbVfYW93Q6Pi0aT0SSknvPXivy', 'Khưu Tuấn Anh',     '0909123456', 'tuananh@ibanking.local',    50000000, 'USER'),
('huyhoang',  '$2y$10$kJeOzfaA43BDW0qk2dfhquJ5X4RAbVfYW93Q6Pi0aT0SSknvPXivy', 'Nguyễn Huy Hoàng',  '0912345678', 'huyhoang@ibanking.local',   30000000, 'USER'),
('chithanh',  '$2y$10$kJeOzfaA43BDW0qk2dfhquJ5X4RAbVfYW93Q6Pi0aT0SSknvPXivy', 'Trương Chí Thành',  '0987654321', 'chithanh@ibanking.local',    5000000, 'USER'),
('phuhuynh',  '$2y$10$kJeOzfaA43BDW0qk2dfhquJ5X4RAbVfYW93Q6Pi0aT0SSknvPXivy', 'Lê Thị Lan',        '0933111222', 'phuhuynh@ibanking.local',  200000000, 'USER');
