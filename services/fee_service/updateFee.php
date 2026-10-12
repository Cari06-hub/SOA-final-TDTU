<?php
require_once "db_fee.php";
try {
$db = database::getConnection();
$sql = "UPDATE HocPhi SET trang_thai_thanh_toan = 'DA_THANH_TOAN' WHERE ma_hp = ?";
$stmt = $db->prepare($sql);
$stmt->execute([$_GET['ma_hp']]);
echo json_encode(['status' => 'success', 'message' => 'Cập nhật thành công']);
} catch (Exception $e) {
    http_response_code(500);
    echo json_encode(['status' => 'error', 'message' => 'Internal server error']);
}