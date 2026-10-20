<?php
header("Access-Control-Allow-Origin: *");
header("Access-Control-Allow-Methods: GET, OPTIONS");
header("Access-Control-Allow-Headers: Content-Type, Authorization");
header("Content-Type: application/json; charset=UTF-8");
if($_SERVER['REQUEST_METHOD'] === 'OPTIONS') {
    http_response_code(200);
    exit();
}
require_once "jwt_helper.php";
$authUser = jwt_require_auth(); // Trả 401 nếu token sai/thiếu
require_once 'db_fee.php';

$mssv = $_GET['mssv'] ;
try{
    $db = database::getConnection();
    $sql = "SELECT sv.mssv, sv.ho_ten_sv, hp.ma_hp, hp.so_tien_can_thanh_toan, hp.trang_thai_thanh_toan FROM sinhvien sv LEFT JOIN hocphi hp ON sv.mssv = hp.mssv WHERE sv.mssv=?;";
    $stmt = $db -> prepare($sql);
    $stmt -> execute([$mssv]);
    
    $data = $stmt->fetch(PDO::FETCH_ASSOC);
    if($data){
        http_response_code(200);
        echo json_encode([
        "data"=> [
            "ma_hp" => $data['ma_hp'],
            "ho_ten_sv" => $data['ho_ten_sv'],
            "so_tien_can_thanh_toan" => (float)$data['so_tien_can_thanh_toan'],
            "trang_thai_thanh_toan" => $data['trang_thai_thanh_toan']
        ]

        ]);
   
    }
    else {
        http_response_code(404);
        echo json_encode(["message" => "Không tìm thấy thông tin học phí"]);
    }
    
}
catch (PDOException $e){
    http_response_code(500);
    echo json_encode(["message" => "lỗi truy vấn"]);
}
