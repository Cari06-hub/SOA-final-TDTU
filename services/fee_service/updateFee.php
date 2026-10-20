<?php
header('Access-Control-Allow-Origin: *');
header('Access-Control-Allow-Methods: PATCH, POST, OPTIONS');
header('Access-Control-Allow-Headers: Content-Type, Authorization');
header('Content-Type: application/json; charset=UTF-8');

if($_SERVER['REQUEST_METHOD'] === 'OPTIONS') {
    http_response_code(200);
    exit();
}

require_once "jwt_helper.php";
$authUser = jwt_require_auth(); // Trả 401 nếu token sai/thiếu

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