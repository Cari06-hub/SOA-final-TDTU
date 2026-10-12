<?php
require_once 'db_auth.php';



    $db = database::getConnection();
    $raw_password = 'admin'; 
    

    $hashed_password = password_hash($raw_password, PASSWORD_BCRYPT);

  
    // ON CONFLICT: Cap nhat thong tin moi de len admin cu neu da ton tai
    $sql = "INSERT INTO TaiKhoan (username, password, ho_ten, sdt, email, so_du_kha_dung) 
            VALUES (:username, :password, :ho_ten, :sdt, :email, :so_du)
            ON CONFLICT (username) 
            DO UPDATE SET 
                password = EXCLUDED.password,
                ho_ten = EXCLUDED.ho_ten,
                sdt = EXCLUDED.sdt,
                email = EXCLUDED.email,
                so_du_kha_dung = EXCLUDED.so_du_kha_dung";
            
    $stmt = $db->prepare($sql);
    $stmt->execute([
        ':username' => 'admin',
        ':password' => $hashed_password,
        ':ho_ten'   => 'admin',
        ':sdt'      => '0909123456',
        ':email'    => 'huyhoang130306@gmail.com',
        ':so_du'    => 5000000000
    ]);

    echo "Thêm / cập nhật admin thành công!";
