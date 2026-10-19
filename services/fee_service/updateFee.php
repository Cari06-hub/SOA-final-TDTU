<?php
require_once "db_fee.php";
$db = database::getConnection();

try {
$db -> beginTransaction();
$sql = "UPDATE HocPhi SET trang_thai_thanh_toan = 'DA_THANH_TOAN' WHERE ma_hp = ?";
$stmt = $db->prepare($sql);
$stmt->execute([$_GET['ma_hp']]);
$db -> commit();
echo json_encode(['status' => 'success', 'message' => 'Cập nhật thành công']);
} catch (Exception $e) {
    if ($db->inTransaction()) {
        $db->rollBack();
    }
    http_response_code(500);
    echo json_encode(["status" => "error", "message" => $e->getMessage()]);
    
}