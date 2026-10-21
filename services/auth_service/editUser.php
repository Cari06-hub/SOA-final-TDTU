<?php
header("Access-Control-Allow-Origin: *");
header("Access-Control-Allow-Methods: PATCH, DELETE, OPTIONS");
header("Access-Control-Allow-Headers: Content-Type, Authorization");
header("Content-Type: application/json; charset=UTF-8");

if ($_SERVER['REQUEST_METHOD'] === 'OPTIONS') {
    http_response_code(200);
    exit();
}

if ($_SERVER['REQUEST_METHOD'] !== 'PATCH') {
    http_response_code(405);
    header("Allow: PATCH, OPTIONS");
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
        "message" => $userId === false ? "ID tài khoản không hợp lệ" : "Bạn chỉ được sửa tài khoản của mình"
    ]);
    exit();
}

$input = json_decode(file_get_contents("php://input"), true);
if (!is_array($input)) {
    http_response_code(400);
    echo json_encode(["status" => "error", "message" => "Dữ liệu JSON không hợp lệ"]);
    exit();
}

$updates = [];
$values = [];

if (array_key_exists('username', $input)) {
    if (!is_string($input['username']) || trim($input['username']) === '' || strlen(trim($input['username'])) > 50) {
        http_response_code(400);
        echo json_encode(["status" => "error", "message" => "Username không hợp lệ"]);
        exit();
    }
    $updates[] = "username = ?";
    $values[] = trim($input['username']);
}

if (array_key_exists('password', $input)) {
    if (!is_string($input['password']) || $input['password'] === '') {
        http_response_code(400);
        echo json_encode(["status" => "error", "message" => "Password không hợp lệ"]);
        exit();
    }
    $updates[] = "password = ?";
    $values[] = password_hash($input['password'], PASSWORD_BCRYPT);
}

if (array_key_exists('ho_ten', $input)) {
    if (!is_string($input['ho_ten']) || trim($input['ho_ten']) === '' || strlen(trim($input['ho_ten'])) > 100) {
        http_response_code(400);
        echo json_encode(["status" => "error", "message" => "Họ tên không hợp lệ"]);
        exit();
    }
    $updates[] = "ho_ten = ?";
    $values[] = trim($input['ho_ten']);
}

foreach (['sdt' => 15, 'email' => 100] as $field => $maxLength) {
    if (!array_key_exists($field, $input)) {
        continue;
    }
    $value = $input[$field];
    if ($value !== null && !is_string($value)) {
        http_response_code(400);
        echo json_encode(["status" => "error", "message" => "$field không hợp lệ"]);
        exit();
    }

    $value = $value === null ? null : trim($value);
    if ($value !== null && strlen($value) > $maxLength) {
        http_response_code(400);
        echo json_encode(["status" => "error", "message" => "$field vượt quá độ dài cho phép"]);
        exit();
    }
    if ($field === 'email' && $value !== null && $value !== '' && !filter_var($value, FILTER_VALIDATE_EMAIL)) {
        http_response_code(400);
        echo json_encode(["status" => "error", "message" => "Email không hợp lệ"]);
        exit();
    }

    $updates[] = "$field = ?";
    $values[] = $value === '' ? null : $value;
}

if (array_key_exists('so_du_kha_dung', $input)) {
    $balance = $input['so_du_kha_dung'];
    if ((!is_int($balance) && !is_float($balance)) ||
        !is_finite((float)$balance) ||
        $balance < 0 || $balance > 9999999999.99 ||
        abs($balance - round($balance, 2)) > 0.0000001) {
        http_response_code(400);
        echo json_encode(["status" => "error", "message" => "Số dư không hợp lệ"]);
        exit();
    }

    $updates[] = "so_du_kha_dung = ?";
    $values[] = number_format((float)$balance, 2, '.', '');
}

if ($updates === []) {
    http_response_code(400);
    echo json_encode(["status" => "error", "message" => "Cần cung cấp ít nhất một trường để cập nhật"]);
    exit();
}

try {
    require_once "db_auth.php";
    $db = database::getConnection();
    $values[] = $userId;
    $stmt = $db->prepare(
        "UPDATE TaiKhoan SET " . implode(', ', $updates) .
        " WHERE id = ? RETURNING id, username, ho_ten, sdt, email, so_du_kha_dung"
    );
    $stmt->execute($values);
    $user = $stmt->fetch(PDO::FETCH_ASSOC);

    if (!$user) {
        http_response_code(404);
        echo json_encode(["status" => "error", "message" => "Không tìm thấy tài khoản"]);
        exit();
    }

    echo json_encode([
        "status" => "success",
        "message" => "Cập nhật tài khoản thành công",
        "data" => $user
    ]);
} catch (PDOException $e) {
    if ($e->getCode() === '23505') {
        http_response_code(409);
        echo json_encode(["status" => "error", "message" => "Username hoặc email đã được sử dụng"]);
    } else {
        error_log("Lỗi cập nhật tài khoản: " . $e->getMessage());
        http_response_code(500);
        echo json_encode(["status" => "error", "message" => "Không thể cập nhật tài khoản"]);
    }
}
?>
