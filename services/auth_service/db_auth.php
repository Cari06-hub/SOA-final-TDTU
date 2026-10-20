<?php
class database {
    private static ?PDO $instance = null;
    private function __construct() {}
    public static function getConnection(): PDO{
        if(self::$instance===null){
$host = 'localhost';
$port = '5432';
$db   = 'db_auth';
$user = 'postgres';
$pass = '123456';

try {
    self::$instance = new PDO("pgsql:host=$host;port=$port;dbname=$db", $user, $pass, [
        PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION
    ]);
}

    catch (PDOException $e) {
    die("LỖI KẾT NỐI DB THẬT SỰ: " . $e->getMessage() . "\n");
}
        }
        return self::$instance;
    }
}
