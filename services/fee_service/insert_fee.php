<?php
require_once 'db_fee.php';
try {
$db = database::getConnection();
$sql = "INSERT INTO HocPhi (ma_hp, mssv, so_tien_can_thanh_toan, trang_thai_thanh_toan) VALUES
    ('HP_52400001_HK1', '52400001', 12500000.00, 'CHUA_THANH_TOAN'),
    ('HP_52400116_HK1', '52400116', 15000000.00, 'CHUA_THANH_TOAN'),
    ('HP_52400162_HK1', '52400162', 11200000.00, 'CHUA_THANH_TOAN')
ON CONFLICT (ma_hp) DO UPDATE SET 
    mssv = EXCLUDED.mssv,
    so_tien_can_thanh_toan = EXCLUDED.so_tien_can_thanh_toan,
    trang_thai_thanh_toan = EXCLUDED.trang_thai_thanh_toan,
    ngay_cap_nhat = CURRENT_TIMESTAMP;";
$db->exec($sql);
echo "Import/Cập nhật học phí thành công!\n";
}
catch (PDOException $e){
    echo "Lỗi truy vấn: " . $e->getMessage() . "\n";
}

