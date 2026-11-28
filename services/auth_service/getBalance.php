<?php
header("Access-Control-Allow-Origin: *");
header("Access-Control-Allow-Methods: GET, OPTIONS");
header("Access-Control-Allow-Headers: Content-Type, Authorization");
header("Content-Type: application/json; charset=UTF-8");

if ($_SERVER['REQUEST_METHOD'] === 'OPTIONS') {
    http_response_code(200);
    exit();
}

require_once "jwt_helper.php";
$authUser = jwt_require_auth();

require_once "db_auth.php";
$db = database::getConnection();

$userId = $authUser['sub'] ?? null;
if (!$userId) {
    http_response_code(401);
    echo json_encode(["status" => "error", "message" => "Không xác định được người dùng"]);
    exit();
}

try {
    $stmt = $db->prepare("SELECT id, username, ho_ten, sdt, email, so_du_kha_dung FROM TaiKhoan WHERE id = ?");
    $stmt->execute([$userId]);
    $user = $stmt->fetch(PDO::FETCH_ASSOC);

    if (!$user) {
        http_response_code(404);
        echo json_encode(["status" => "error", "message" => "Không tìm thấy tài khoản"]);
        exit();
    }

    echo json_encode([
        "status" => "success",
        "data" => [
            "id"             => (int)$user['id'],
            "username"       => $user['username'],
            "ho_ten"         => $user['ho_ten'],
            "sdt"            => $user['sdt'],
            "email"          => $user['email'],
            "so_du_kha_dung" => (float)$user['so_du_kha_dung']
        ]
    ]);
} catch (PDOException $e) {
    http_response_code(500);
    echo json_encode(["status" => "error", "message" => "Lỗi truy vấn"]);
}
