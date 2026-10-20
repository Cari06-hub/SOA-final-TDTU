<?php

header('Access-Control-Allow-Origin: *');
header('Access-Control-Allow-Methods: GET, OPTIONS');
header('Access-Control-Allow-Headers: Content-Type, Authorization');
header('Content-Type: application/json');

if($_SERVER['REQUEST_METHOD'] === 'OPTIONS') {
    http_response_code(200);
    exit();
}

require_once "jwt_helper.php";
$authUser = jwt_require_auth(); // Trả 401 nếu token sai/thiếu

require_once 'db_fee.php';




$ma_hp = $_GET['ma_hp'];

$sql = "SELECT trang_thai_thanh_toan FROM HocPhi WHERE ma_hp = ?";
$pdo = database::getConnection();
try {

    
    $stmt = $pdo->prepare($sql); 
    $stmt->execute([$ma_hp]);
    $result = $stmt->fetch(PDO::FETCH_ASSOC);
    if ($result==null) {
        echo json_encode(['status' => 'error', 'message' => 'Không tìm thấy học phí']);
    } else {
        $row = $result;
        $isPaid = ($row['trang_thai_thanh_toan'] === 'DA_THANH_TOAN');
        echo json_encode([
            'status' => 'success',
            'isPaid' => $isPaid
        ]);
    }
} catch (Exception $e) {
    http_response_code(500);
    echo json_encode(['status' => 'error', 'message' => 'Internal server error']);
}