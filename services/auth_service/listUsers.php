<?php
header("Access-Control-Allow-Origin: *");
header("Access-Control-Allow-Methods: GET, OPTIONS");
header("Access-Control-Allow-Headers: Content-Type, Authorization");
header("Content-Type: application/json; charset=UTF-8");

if ($_SERVER['REQUEST_METHOD'] === 'OPTIONS') {
    http_response_code(200);
    exit();
}

if ($_SERVER['REQUEST_METHOD'] !== 'GET') {
    http_response_code(405);
    header("Allow: GET, OPTIONS");
    echo json_encode(["status" => "error", "message" => "Phương thức không được hỗ trợ"]);
    exit();
}

require_once "jwt_helper.php";
jwt_require_auth();

try {
    require_once "db_auth.php";
    $db = database::getConnection();
    $stmt = $db->query(
        "SELECT id, username, ho_ten, sdt, email, so_du_kha_dung
         FROM TaiKhoan
         ORDER BY id"
    );
    $users = $stmt->fetchAll(PDO::FETCH_ASSOC);

    echo json_encode([
        "status" => "success",
        "data" => $users
    ]);
} catch (PDOException $e) {
    error_log("Lỗi lấy danh sách tài khoản: " . $e->getMessage());
    http_response_code(500);
    echo json_encode(["status" => "error", "message" => "Không thể lấy danh sách tài khoản"]);
}
?>
