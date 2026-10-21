<?php
header('Access-Control-Allow-Origin: *');
header('Access-Control-Allow-Methods: DELETE, OPTIONS');
header('Access-Control-Allow-Headers: Content-Type, Authorization');
header('Content-Type: application/json; charset=UTF-8');

if ($_SERVER['REQUEST_METHOD'] === 'OPTIONS') {
    http_response_code(200);
    exit();
}

if ($_SERVER['REQUEST_METHOD'] !== 'DELETE') {
    http_response_code(405);
    header('Allow: DELETE, OPTIONS');
    echo json_encode(['status' => 'error', 'message' => 'Phương thức không được hỗ trợ']);
    exit();
}

require_once "jwt_helper.php";
jwt_require_auth();

$maHp = $_GET['ma_hp'] ?? null;
if (!is_string($maHp) || trim($maHp) === '' || strlen(trim($maHp)) > 50) {
    http_response_code(400);
    echo json_encode(['status' => 'error', 'message' => 'Mã học phí không hợp lệ']);
    exit();
}

try {
    require_once "db_fee.php";
    $db = database::getConnection();
    $stmt = $db->prepare(
        "DELETE FROM HocPhi
         WHERE ma_hp = ?
         RETURNING ma_hp, mssv, so_tien_can_thanh_toan, trang_thai_thanh_toan"
    );
    $stmt->execute([trim($maHp)]);
    $fee = $stmt->fetch(PDO::FETCH_ASSOC);

    if (!$fee) {
        http_response_code(404);
        echo json_encode(['status' => 'error', 'message' => 'Không tìm thấy khoản học phí']);
        exit();
    }

    echo json_encode([
        'status' => 'success',
        'message' => 'Xóa học phí thành công',
        'data' => $fee
    ]);
} catch (PDOException $e) {
    error_log("Lỗi xóa học phí: " . $e->getMessage());
    http_response_code(500);
    echo json_encode(['status' => 'error', 'message' => 'Không thể xóa học phí']);
}
?>
