<?php
header("Access-Control-Allow-Origin: *");
header("Access-Control-Allow-Methods: POST, OPTIONS");
header("Access-Control-Allow-Headers: Content-Type, Authorization");
header("Content-Type: application/json; charset=UTF-8");

if ($_SERVER['REQUEST_METHOD'] === 'OPTIONS') {
    http_response_code(200);
    exit();
}

require_once "jwt_helper.php";
$authUser = jwt_require_auth(); // Trả 401 nếu token sai/thiếu

require_once "db_auth.php";


$input = json_decode(file_get_contents("php://input"), true);
$userId = $input['user_id'] ?? null;
$amount = $input['amount'] ?? 0;

if (!$userId || $amount <= 0) {
    http_response_code(400);
    echo json_encode(["status" => "error", "message" => "Dữ liệu trừ tiền không hợp lệ"]);
    exit();
}

$db = database::getConnection();
try {
    $db->beginTransaction();


    $updateStmt = $db->prepare(
        "UPDATE TaiKhoan
         SET so_du_kha_dung = so_du_kha_dung - ?
         WHERE id = ? AND so_du_kha_dung >= ?"
    );
    $updateStmt->execute([$amount, $userId, $amount]);

    if ($updateStmt->rowCount() === 0) {
        $db->rollBack();
        http_response_code(400);
        echo json_encode(["status" => "error", "message" => "Số dư không đủ hoặc tài khoản không tồn tại"]);
        exit();
    }

    $db->commit();
    echo json_encode(["status" => "success", "message" => "Trừ tiền thành công"]);
} catch (Exception $e) {
    if ($db->inTransaction()) {
        $db->rollBack();
    }
    http_response_code(500);
    echo json_encode(["status" => "error", "message" => $e->getMessage()]);
}
exit();
