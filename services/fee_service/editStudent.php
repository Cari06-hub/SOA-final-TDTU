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

$mssv = $_GET['mssv'] ?? null;
if (!is_string($mssv) || trim($mssv) === '' || strlen(trim($mssv)) > 20) {
    http_response_code(400);
    echo json_encode(['status' => 'error', 'message' => 'MSSV không hợp lệ']);
    exit();
}
$mssv = trim($mssv);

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
        echo json_encode(['status' => 'error', 'message' => 'MSSV mới không hợp lệ']);
        exit();
    }
    $updates[] = 'mssv = ?';
    $values[] = trim($input['mssv']);
}

if (array_key_exists('ho_ten_sv', $input)) {
    if (!is_string($input['ho_ten_sv']) || trim($input['ho_ten_sv']) === '' || strlen(trim($input['ho_ten_sv'])) > 100) {
        http_response_code(400);
        echo json_encode(['status' => 'error', 'message' => 'Họ tên sinh viên không hợp lệ']);
        exit();
    }
    $updates[] = 'ho_ten_sv = ?';
    $values[] = trim($input['ho_ten_sv']);
}

if ($updates === []) {
    http_response_code(400);
    echo json_encode(['status' => 'error', 'message' => 'Cần cung cấp ít nhất một trường để cập nhật']);
    exit();
}

try {
    require_once "db_fee.php";
    $db = database::getConnection();
    $values[] = $mssv;
    $stmt = $db->prepare(
        "UPDATE SinhVien SET " . implode(', ', $updates) . "
         WHERE mssv = ?
         RETURNING mssv, ho_ten_sv"
    );
    $stmt->execute($values);
    $student = $stmt->fetch(PDO::FETCH_ASSOC);

    if (!$student) {
        http_response_code(404);
        echo json_encode(['status' => 'error', 'message' => 'Không tìm thấy sinh viên']);
        exit();
    }

    echo json_encode([
        'status' => 'success',
        'message' => 'Cập nhật sinh viên thành công',
        'data' => $student
    ]);
} catch (PDOException $e) {
    if ($e->getCode() === '23505') {
        http_response_code(409);
        echo json_encode(['status' => 'error', 'message' => 'MSSV đã tồn tại']);
    } else {
        error_log("Lỗi cập nhật sinh viên: " . $e->getMessage());
        http_response_code(500);
        echo json_encode(['status' => 'error', 'message' => 'Không thể cập nhật sinh viên']);
    }
}
?>
