<?php


define('JWT_SECRET', 'GK_KTHDV_JWT_SECRET_2024');
define('JWT_EXPIRE_SECONDS', 7200); // 2 giờ

function jwt_base64url_encode(string $data): string {
    return rtrim(strtr(base64_encode($data), '+/', '-_'), '=');
}

function jwt_base64url_decode(string $data): string {
    $padded = str_pad(strtr($data, '-_', '+/'), strlen($data) % 4, '=', STR_PAD_RIGHT);
    return base64_decode($padded);
}


function jwt_encode(array $payload, string $secret = JWT_SECRET): string {
    $header  = jwt_base64url_encode(json_encode(['alg' => 'HS256', 'typ' => 'JWT']));
    $payload['iat'] = time();
    $payload['exp'] = time() + JWT_EXPIRE_SECONDS;
    $body    = jwt_base64url_encode(json_encode($payload));
    $sig     = jwt_base64url_encode(hash_hmac('sha256', "$header.$body", $secret, true));
    return "$header.$body.$sig";
}


function jwt_decode(string $token, string $secret = JWT_SECRET) {
    $parts = explode('.', $token);
    if (count($parts) !== 3) return false;

    [$header, $body, $sig] = $parts;
    $expected = jwt_base64url_encode(hash_hmac('sha256', "$header.$body", $secret, true));

    if (!hash_equals($expected, $sig)) return false;

    $payload = json_decode(jwt_base64url_decode($body), true);
    if (!$payload) return false;

   
    if (isset($payload['exp']) && $payload['exp'] < time()) return false;

    return $payload;
}


function jwt_require_auth(): array {
    $auth = $_SERVER['HTTP_AUTHORIZATION'] ?? '';
    if (empty($auth) && function_exists('apache_request_headers')) {
        $headers = apache_request_headers();
        $auth = $headers['Authorization'] ?? '';
    }

    if (!preg_match('/^Bearer\s+(.+)$/i', $auth, $m)) {
        http_response_code(401);
        echo json_encode(['status' => 'error', 'message' => 'Thiếu hoặc sai định dạng Authorization header']);
        exit();
    }

    $payload = jwt_decode($m[1]);
    if (!$payload) {
        http_response_code(401);
        echo json_encode(['status' => 'error', 'message' => 'Token không hợp lệ hoặc đã hết hạn']);
        exit();
    }

    return $payload;
}
