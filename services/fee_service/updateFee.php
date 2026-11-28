<?php
header('Access-Control-Allow-Origin: *');
header('Access-Control-Allow-Methods: PATCH, POST, GET, OPTIONS');
header('Access-Control-Allow-Headers: Content-Type, Authorization');
header('Content-Type: application/json; charset=UTF-8');

if($_SERVER['REQUEST_METHOD'] === 'OPTIONS') {
    http_response_code(200);
    exit();
}

require_once "jwt_helper.php";
$authUser = jwt_require_auth();

require_once "db_fee.php";
$db = database::getConnection();

$ma_hp = $_GET['ma_hp'] ?? null;
if (!$ma_hp) {
    http_response_code(400);
    echo json_encode(['status' => 'error', 'message' => 'Thiếu mã học phí']);
    exit();
}

try {
    $db->beginTransaction();

    // Dùng SELECT FOR UPDATE để lock row, tránh 2 transaction cùng update
    $lockStmt = $db->prepare(
        "SELECT trang_thai_thanh_toan FROM HocPhi WHERE ma_hp = ? FOR UPDATE"
    );
    $lockStmt->execute([$ma_hp]);
    $row = $lockStmt->fetch(PDO::FETCH_ASSOC);

    if (!$row) {
        $db->rollBack();
        http_response_code(404);
        echo json_encode(['status' => 'error', 'message' => 'Không tìm thấy học phí']);
        exit();
    }

    if ($row['trang_thai_thanh_toan'] === 'DA_THANH_TOAN') {
        $db->rollBack();
        http_response_code(409);
        echo json_encode(['status' => 'error', 'message' => 'Học phí đã được thanh toán trước đó']);
        exit();
    }

    // Chỉ update nếu CHƯA thanh toán (atomic conditional update)
    $sql = "UPDATE HocPhi SET trang_thai_thanh_toan = 'DA_THANH_TOAN'
            WHERE ma_hp = ? AND trang_thai_thanh_toan = 'CHUA_THANH_TOAN'";
    $stmt = $db->prepare($sql);
    $stmt->execute([$ma_hp]);

    if ($stmt->rowCount() === 0) {
        $db->rollBack();
        http_response_code(409);
        echo json_encode(['status' => 'error', 'message' => 'Học phí đã được thanh toán bởi giao dịch khác']);
        exit();
    }

    $db->commit();
    echo json_encode(['status' => 'success', 'message' => 'Cập nhật thành công']);
} catch (Exception $e) {
    if ($db->inTransaction()) {
        $db->rollBack();
    }
    http_response_code(500);
    echo json_encode(["status" => "error", "message" => $e->getMessage()]);
}
