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

$mssv = $_GET['mssv'] ?? null;
if (!is_string($mssv) || trim($mssv) === '' || strlen(trim($mssv)) > 20) {
    http_response_code(400);
    echo json_encode(['status' => 'error', 'message' => 'MSSV không hợp lệ']);
    exit();
}

try {
    require_once "db_fee.php";
    $db = database::getConnection();
    $stmt = $db->prepare(
        "DELETE FROM SinhVien
         WHERE mssv = ?
         RETURNING mssv, ho_ten_sv"
    );
    $stmt->execute([trim($mssv)]);
    $student = $stmt->fetch(PDO::FETCH_ASSOC);

    if (!$student) {
        http_response_code(404);
        echo json_encode(['status' => 'error', 'message' => 'Không tìm thấy sinh viên']);
        exit();
    }

    echo json_encode([
        'status' => 'success',
        'message' => 'Xóa sinh viên thành công',
        'data' => $student
    ]);
} catch (PDOException $e) {
    if ($e->getCode() === '23503') {
        http_response_code(409);
        echo json_encode(['status' => 'error', 'message' => 'Không thể xóa sinh viên đang có khoản học phí liên kết']);
    } else {
        error_log("Lỗi xóa sinh viên: " . $e->getMessage());
        http_response_code(500);
        echo json_encode(['status' => 'error', 'message' => 'Không thể xóa sinh viên']);
    }
}
?>
