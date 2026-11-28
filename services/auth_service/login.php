<?php
header("Access-Control-Allow-Origin: *");
header("Content-Type: application/json; charset=UTF-8");
header("Access-Control-Allow-Methods: POST, GET, OPTIONS");
header("Access-Control-Allow-Headers: Content-Type, Authorization");
if($_SERVER['REQUEST_METHOD'] === 'OPTIONS') {
    http_response_code(200);
    exit();
}

require_once "db_auth.php";
require_once "jwt_helper.php";
$pdo = database::getConnection();

$input = json_decode(file_get_contents("php://input"), true);
$username = $input['username'] ?? '';
$password = $input['password'] ?? '';

if (empty($username) || empty($password)) {
    http_response_code(400);
    echo json_encode(["status" => "error", "message" => "Thiếu thông tin đăng nhập"]);
    exit();
}

$stmt = $pdo->prepare("SELECT id, username, password, ho_ten, sdt, email, so_du_kha_dung, role FROM TaiKhoan WHERE username = ?");
$stmt->execute([$username]);
$user = $stmt->fetch(PDO::FETCH_ASSOC);

if ($user && password_verify($password, $user['password'])) {
    // Tạo JWT access token
    $token = jwt_encode([
        'sub'      => $user['id'],
        'username' => $user['username'],
        'ho_ten'   => $user['ho_ten'],
        'email'    => $user['email'],
        'role'     => $user['role'] ?? 'user',
    ]);

    http_response_code(200);
    echo json_encode([
        "status"       => "success",
        "message"      => "Đăng nhập thành công",
        "access_token" => $token,
        "token_type"   => "Bearer",
        "expires_in"   => JWT_EXPIRE_SECONDS,
        "data" => [
            "id"              => $user['id'],
            "ho_ten"          => $user['ho_ten'],
            "sdt"             => $user['sdt'],
            "email"           => $user['email'],
            "so_du_kha_dung"  => $user['so_du_kha_dung']
        ]
    ]);
} else {
    http_response_code(401);
    echo json_encode([
        "status"  => "error",
        "message" => "Sai tài khoản hoặc mật khẩu"
    ]);
}
exit();
