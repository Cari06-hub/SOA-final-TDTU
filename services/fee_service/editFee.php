<?php
header('Access-Control-Allow-Origin: *');
header('Access-Control-Allow-Methods: PATCH, DELETE, OPTIONS');
header('Access-Control-Allow-Headers: Content-Type, Authorization');
header('Content-Type: application/json; charset=UTF-8');

if ($_SERVER['REQUEST_METHOD'] === 'OPTIONS') {
    http_response_code(200);
    exit();
}

if ($_SERVER['REQUEST_METHOD'] !== 'PATCH') {
    http_response_code(405);
    header('Allow: PATCH, OPTIONS');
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
$maHp = trim($maHp);

$input = json_decode(file_get_contents("php://input"), true);
if (!is_array($input)) {
    http_response_code(400);
    echo json_encode(['status' => 'error', 'message' => 'Dữ liệu JSON không hợp lệ']);
    exit();
}

$updates = [];
$values = [];

if (array_key_exists('mssv', $input)) {
    if (!is_string($input['mssv']) || trim($input['mssv']) === '' || strlen(trim($input['mssv'])) > 20) {
        http_response_code(400);
        echo json_encode(['status' => 'error', 'message' => 'MSSV không hợp lệ']);
        exit();
    }
    $updates[] = 'mssv = ?';
    $values[] = trim($input['mssv']);
}

if (array_key_exists('so_tien_can_thanh_toan', $input)) {
    $amount = $input['so_tien_can_thanh_toan'];
    if (!is_numeric($amount) || !is_finite((float)$amount) ||
        (float)$amount <= 0 || (float)$amount > 9999999999.99) {
        http_response_code(400);
        echo json_encode(['status' => 'error', 'message' => 'Số tiền học phí không hợp lệ']);
        exit();
    }
    $updates[] = 'so_tien_can_thanh_toan = ?';
    $values[] = $amount;
}

if ($updates === []) {
    http_response_code(400);
    echo json_encode(['status' => 'error', 'message' => 'Cần cung cấp ít nhất một trường để cập nhật']);
    exit();
}

try {
    require_once "db_fee.php";
    $db = database::getConnection();
    $values[] = $maHp;
    $stmt = $db->prepare(
        "UPDATE HocPhi SET " . implode(', ', $updates) .
        " WHERE ma_hp = ? RETURNING ma_hp, mssv, so_tien_can_thanh_toan, trang_thai_thanh_toan"
    );
    $stmt->execute($values);
    $fee = $stmt->fetch(PDO::FETCH_ASSOC);

    if (!$fee) {
        http_response_code(404);
        echo json_encode(['status' => 'error', 'message' => 'Không tìm thấy khoản học phí']);
        exit();
    }

    echo json_encode([
        'status' => 'success',
        'message' => 'Cập nhật học phí thành công',
        'data' => $fee
    ]);
} catch (PDOException $e) {
    if ($e->getCode() === '23503') {
        http_response_code(404);
        echo json_encode(['status' => 'error', 'message' => 'Không tìm thấy sinh viên với MSSV đã cung cấp']);
    } else {
        error_log("Lỗi cập nhật học phí: " . $e->getMessage());
        http_response_code(500);
        echo json_encode(['status' => 'error', 'message' => 'Không thể cập nhật học phí']);
    }
}
?>
