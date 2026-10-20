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

$mssv = $input['mssv'] ?? null;
$fullName = $input['ho_ten_sv'] ?? null;

if (!is_string($mssv) || !is_string($fullName)) {
    http_response_code(400);
    echo json_encode([
        'status' => 'error',
        'message' => 'mssv và ho_ten_sv là bắt buộc và phải là chuỗi'
    ]);
    exit();
}

$mssv = trim($mssv);
$fullName = trim($fullName);
if ($mssv === '' || strlen($mssv) > 20 || $fullName === '' || strlen($fullName) > 100) {
    http_response_code(400);
    echo json_encode([
        'status' => 'error',
        'message' => 'MSSV hoặc họ tên không hợp lệ hay vượt quá độ dài cho phép'
    ]);
    exit();
}

try {
    $db = database::getConnection();
    $stmt = $db->prepare(
        "INSERT INTO SinhVien (mssv, ho_ten_sv)
         VALUES (?, ?)
         RETURNING mssv, ho_ten_sv"
    );
    $stmt->execute([$mssv, $fullName]);
    $student = $stmt->fetch(PDO::FETCH_ASSOC);

    http_response_code(201);
    echo json_encode([
        'status' => 'success',
        'message' => 'Tạo sinh viên thành công',
        'data' => $student
    ]);
} catch (PDOException $e) {
    if ($e->getCode() === '23505') {
        http_response_code(409);
        echo json_encode(['status' => 'error', 'message' => 'MSSV đã tồn tại']);
    } else {
        error_log("Lỗi tạo sinh viên: " . $e->getMessage());
        http_response_code(500);
        echo json_encode(['status' => 'error', 'message' => 'Không thể tạo sinh viên']);
    }
}
?>
