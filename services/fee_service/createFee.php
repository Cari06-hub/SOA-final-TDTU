<?php
header('Access-Control-Allow-Origin: *');
header('Access-Control-Allow-Methods: POST, OPTIONS');
header('Access-Control-Allow-Headers: Content-Type, Authorization');
header('Content-Type: application/json; charset=UTF-8');

if ($_SERVER['REQUEST_METHOD'] === 'OPTIONS') {
    http_response_code(200);
    exit();
}

if ($_SERVER['REQUEST_METHOD'] !== 'POST') {
    http_response_code(405);
    header('Allow: POST, OPTIONS');
    echo json_encode(['status' => 'error', 'message' => 'Phương thức không được hỗ trợ']);
    exit();
}

require_once "jwt_helper.php";
jwt_require_auth();

$input = json_decode(file_get_contents("php://input"), true);
if (!is_array($input)) {
    http_response_code(400);
    echo json_encode(['status' => 'error', 'message' => 'Dữ liệu JSON không hợp lệ']);
    exit();
}

$maHp = $input['ma_hp'] ?? null;
$mssv = $input['mssv'] ?? null;
$amount = $input['so_tien_can_thanh_toan'] ?? null;

if (!is_string($maHp) || !is_string($mssv)) {
    http_response_code(400);
    echo json_encode([
        'status' => 'error',
        'message' => 'ma_hp và mssv phải là chuỗi hợp lệ'
    ]);
    exit();
}

$maHp = trim($maHp);
$mssv = trim($mssv);
if ($maHp === '' || strlen($maHp) > 50 ||
    $mssv === '' || strlen($mssv) > 20 ||
    !is_numeric($amount) || !is_finite((float)$amount) ||
    (float)$amount <= 0 || (float)$amount > 9999999999.99) {
    http_response_code(400);
    echo json_encode([
        'status' => 'error',
        'message' => 'Cần ma_hp, mssv hợp lệ và so_tien_can_thanh_toan lớn hơn 0'
    ]);
    exit();
}

try {
    $db = database::getConnection();
    $stmt = $db->prepare(
        "INSERT INTO HocPhi (ma_hp, mssv, so_tien_can_thanh_toan, trang_thai_thanh_toan)
         VALUES (?, ?, ?, 'CHUA_THANH_TOAN')
         RETURNING ma_hp, mssv, so_tien_can_thanh_toan, trang_thai_thanh_toan"
    );
    $stmt->execute([$maHp, $mssv, $amount]);
    $fee = $stmt->fetch(PDO::FETCH_ASSOC);

    http_response_code(201);
    echo json_encode([
        'status' => 'success',
        'message' => 'Tạo học phí thành công',
        'data' => $fee
    ]);
} catch (PDOException $e) {
    if ($e->getCode() === '23505') {
        http_response_code(409);
        echo json_encode(['status' => 'error', 'message' => 'Mã học phí đã tồn tại']);
    } elseif ($e->getCode() === '23503') {
        http_response_code(404);
        echo json_encode(['status' => 'error', 'message' => 'Không tìm thấy sinh viên với MSSV đã cung cấp']);
    } else {
        error_log("Lỗi tạo học phí: " . $e->getMessage());
        http_response_code(500);
        echo json_encode(['status' => 'error', 'message' => 'Không thể tạo học phí']);
    }
}
?>
