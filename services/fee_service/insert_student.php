<?php
require_once 'db_fee.php';
try {$db = database::getConnection();
$sql = "INSERT INTO SinhVien (mssv, ho_ten_sv) VALUES
    ('52400001', 'Khưu Tuấn Anh'),
    ('52400116', 'Nguyễn Huy Hoàng'),
    ('52400162', 'Trương Chí Thành')
    ON CONFLICT (mssv) DO NOTHING;";
$db -> exec($sql);
}
catch (PDOException $e){
    echo "Lỗi truy vấn" ;
}