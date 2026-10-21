<?php
header("Access-Control-Allow-Origin: *");
header("Access-Control-Allow-Methods: DELETE, OPTIONS");
header("Access-Control-Allow-Headers: Content-Type, Authorization");
header("Content-Type: application/json; charset=UTF-8");

if ($_SERVER['REQUEST_METHOD'] === 'OPTIONS') {
    http_response_code(200);
    exit();
}

if ($_SERVER['REQUEST_METHOD'] !== 'DELETE') {
    http_response_code(405);
    header("Allow: DELETE, OPTIONS");
    echo json_encode(["status" => "error", "message" => "Phương thức không được hỗ trợ"]);
    exit();
}

require_once "jwt_helper.php";
$authUser = jwt_require_auth();

$userId = filter_var($_GET['id'] ?? null, FILTER_VALIDATE_INT, [
    'options' => ['min_range' => 1]
]);
if ($userId === false || !isset($authUser['sub']) || (string)$authUser['sub'] !== (string)$userId) {
    http_response_code($userId === false ? 400 : 403);
    echo json_encode([
        "status" => "error",
        "message" => $userId === false ? "ID tài khoản không hợp lệ" : "Bạn chỉ được xóa tài khoản của mình"
    ]);
    exit();
}

try {
    require_once "db_auth.php";
    $db = database::getConnection();
    $stmt = $db->prepare(
        "DELETE FROM TaiKhoan
         WHERE id = ?
         RETURNING id, username"
    );
    $stmt->execute([$userId]);
    $user = $stmt->fetch(PDO::FETCH_ASSOC);

    if (!$user) {
        http_response_code(404);
        echo json_encode(["status" => "error", "message" => "Không tìm thấy tài khoản"]);
        exit();
    }

    echo json_encode([
        "status" => "success",
        "message" => "Xóa tài khoản thành công",
        "data" => $user
    ]);
} catch (PDOException $e) {
    error_log("Lỗi xóa tài khoản: " . $e->getMessage());
    http_response_code(500);
    echo json_encode(["status" => "error", "message" => "Không thể xóa tài khoản"]);
}
?>
