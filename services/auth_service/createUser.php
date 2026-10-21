<?php
header("Access-Control-Allow-Origin: *");
header("Access-Control-Allow-Methods: POST, OPTIONS");
header("Access-Control-Allow-Headers: Content-Type, Authorization");
header("Content-Type: application/json; charset=UTF-8");

if ($_SERVER['REQUEST_METHOD'] === 'OPTIONS') {
    http_response_code(200);
    exit();
}

if ($_SERVER['REQUEST_METHOD'] !== 'POST') {
    http_response_code(405);
    header("Allow: POST, OPTIONS");
    echo json_encode(["status" => "error", "message" => "Phương thức không được hỗ trợ"]);
    exit();
}

require_once "db_auth.php";

$input = json_decode(file_get_contents("php://input"), true);
if (!is_array($input)) {
    http_response_code(400);
    echo json_encode(["status" => "error", "message" => "Dữ liệu JSON không hợp lệ"]);
    exit();
}

$username = $input['username'] ?? null;
$password = $input['password'] ?? '';
$fullName = $input['ho_ten'] ?? null;
$phone = $input['sdt'] ?? null;
$email = $input['email'] ?? null;
$balance = array_key_exists('so_du_kha_dung', $input) ? $input['so_du_kha_dung'] : 0;

if (!is_string($username) || $username === '' ||
    !is_string($password) || $password === '' ||
    !is_string($fullName) || $fullName === '' ||
    ($phone !== null && !is_string($phone)) ||
    ($email !== null && !is_string($email))) {
    http_response_code(400);
    echo json_encode(["status" => "error", "message" => "username, password và ho_ten là bắt buộc"]);
    exit();
}

if ((!is_int($balance) && !is_float($balance)) ||
    !is_finite((float)$balance) ||
    $balance < 0 || $balance > 9999999999.99 ||
    abs($balance - round($balance, 2)) > 0.0000001) {
    http_response_code(400);
    echo json_encode(["status" => "error", "message" => "Số dư không hợp lệ"]);
    exit();
}

$username = trim($username);
$fullName = trim($fullName);
$phone = $phone === null ? null : trim($phone);
$email = $email === null ? null : trim($email);

if ($username === '' || $fullName === '') {
    http_response_code(400);
    echo json_encode(["status" => "error", "message" => "username, password và ho_ten là bắt buộc"]);
    exit();
}

if (strlen($username) > 50 || strlen($fullName) > 100 ||
    ($phone !== null && strlen($phone) > 15) ||
    ($email !== null && strlen($email) > 100)) {
    http_response_code(400);
    echo json_encode(["status" => "error", "message" => "Thông tin tài khoản vượt quá độ dài cho phép"]);
    exit();
}

if ($email !== null && $email !== '' && !filter_var($email, FILTER_VALIDATE_EMAIL)) {
    http_response_code(400);
    echo json_encode(["status" => "error", "message" => "Email không hợp lệ"]);
    exit();
}

try {
    $db = database::getConnection();
    $stmt = $db->prepare(
        "INSERT INTO TaiKhoan (username, password, ho_ten, sdt, email, so_du_kha_dung)
         VALUES (?, ?, ?, ?, ?, ?)
         RETURNING id, username, ho_ten, sdt, email, so_du_kha_dung"
    );
    $stmt->execute([
        $username,
        password_hash($password, PASSWORD_BCRYPT),
        $fullName,
        $phone === '' ? null : $phone,
        $email === '' ? null : $email,
        number_format((float)$balance, 2, '.', '')
    ]);
    $user = $stmt->fetch(PDO::FETCH_ASSOC);

    http_response_code(201);
    echo json_encode([
        "status" => "success",
        "message" => "Tạo tài khoản thành công",
        "data" => $user
    ]);
} catch (PDOException $e) {
    if ($e->getCode() === '23505') {
        http_response_code(409);
        echo json_encode(["status" => "error", "message" => "Username hoặc email đã được sử dụng"]);
    } else {
        error_log("Lỗi tạo tài khoản: " . $e->getMessage());
        http_response_code(500);
        echo json_encode(["status" => "error", "message" => "Không thể tạo tài khoản"]);
    }
}
?>
