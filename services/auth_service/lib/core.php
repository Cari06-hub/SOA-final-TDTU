<?php
/**
 * Thư viện lõi dùng chung trong 1 service PHP:
 *  - cấu hình qua biến môi trường
 *  - kết nối PostgreSQL (PDO)
 *  - chuẩn hóa response JSON / lỗi
 *  - xác thực JWT (HS256), API key nội bộ
 *  - router REST đơn giản
 *  - log JSON có request-id (tracing)
 *
 * Mỗi microservice giữ bản sao riêng của file này (không chia sẻ code runtime giữa các service).
 */
declare(strict_types=1);

const SERVICE_NAME_DEFAULT = 'php-service';

function env(string $key, ?string $default = null): ?string {
    $v = getenv($key);
    return ($v === false || $v === '') ? $default : $v;
}

final class HttpError extends Exception {
    public function __construct(public int $httpStatus, public string $errorCode, string $message, public array $details = []) {
        parent::__construct($message);
    }
}

/* ------------------------------------------------------------------ request context */

function request_id(): string {
    static $rid = null;
    if ($rid === null) {
        $incoming = $_SERVER['HTTP_X_REQUEST_ID'] ?? '';
        $rid = preg_match('/^[A-Za-z0-9\-_.]{8,64}$/', $incoming) ? $incoming : bin2hex(random_bytes(8));
    }
    return $rid;
}

function log_json(string $level, string $msg, array $ctx = []): void {
    $line = json_encode(array_merge([
        'ts' => date('c'),
        'level' => $level,
        'service' => env('SERVICE_NAME', SERVICE_NAME_DEFAULT),
        'request_id' => request_id(),
        'msg' => $msg,
    ], $ctx), JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    file_put_contents('php://stderr', $line . PHP_EOL);
}

/* ------------------------------------------------------------------ database */

function db(): PDO {
    static $pdo = null;
    if ($pdo === null) {
        $dsn = sprintf('pgsql:host=%s;port=%s;dbname=%s', env('DB_HOST', 'localhost'), env('DB_PORT', '5432'), env('DB_NAME'));
        try {
            $pdo = new PDO($dsn, env('DB_USER', 'postgres'), env('DB_PASSWORD', '123456'), [
                PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
                PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
                PDO::ATTR_EMULATE_PREPARES => false,
            ]);
        } catch (PDOException $e) {
            log_json('error', 'db_connect_failed', ['error' => $e->getMessage()]);
            throw new HttpError(503, 'DATABASE_UNAVAILABLE', 'Không kết nối được cơ sở dữ liệu');
        }
    }
    return $pdo;
}

/** Chạy $fn trong 1 transaction; tự rollback khi có exception. */
function in_transaction(callable $fn) {
    $pdo = db();
    $pdo->beginTransaction();
    try {
        $result = $fn($pdo);
        $pdo->commit();
        return $result;
    } catch (Throwable $e) {
        if ($pdo->inTransaction()) $pdo->rollBack();
        throw $e;
    }
}

/* ------------------------------------------------------------------ responses */

function send_json(int $status, array $body): void {
    http_response_code($status);
    header('Content-Type: application/json; charset=UTF-8');
    header('X-Request-ID: ' . request_id());
    echo json_encode($body, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
}

function ok($data = null, int $status = 200, ?string $message = null): void {
    $body = ['status' => 'success'];
    if ($message !== null) $body['message'] = $message;
    $body['data'] = $data;
    send_json($status, $body);
}

function send_error(HttpError $e): void {
    $err = ['code' => $e->errorCode, 'message' => $e->getMessage()];
    if ($e->details) $err['details'] = $e->details;
    send_json($e->httpStatus, ['status' => 'error', 'error' => $err, 'request_id' => request_id()]);
}

/* ------------------------------------------------------------------ input */

function json_body(): array {
    $raw = file_get_contents('php://input');
    if ($raw === '' || $raw === false) return [];
    $data = json_decode($raw, true);
    if (!is_array($data)) throw new HttpError(400, 'INVALID_JSON', 'Body phải là JSON object hợp lệ');
    return $data;
}

/** Kiểm tra nhanh các trường; $rules: field => [required(bool), callable validator, message] */
function validate(array $input, array $rules): array {
    $errors = [];
    foreach ($rules as $field => [$required, $check, $message]) {
        $present = array_key_exists($field, $input) && $input[$field] !== null && $input[$field] !== '';
        if (!$present) {
            if ($required) $errors[$field] = 'Bắt buộc';
            continue;
        }
        if (!$check($input[$field])) $errors[$field] = $message;
    }
    if ($errors) throw new HttpError(422, 'VALIDATION_ERROR', 'Dữ liệu không hợp lệ', $errors);
    return $input;
}

function is_money($v): bool {
    if (is_int($v) || is_float($v)) $v = (string)$v;
    return is_string($v) && preg_match('/^\d{1,13}(\.\d{1,2})?$/', $v) === 1;
}

function money_str($v): string {
    return number_format((float)$v, 2, '.', '');
}

/* ------------------------------------------------------------------ auth */

function b64url_encode(string $d): string { return rtrim(strtr(base64_encode($d), '+/', '-_'), '='); }
function b64url_decode(string $d): string {
    $r = strlen($d) % 4;
    if ($r) $d .= str_repeat('=', 4 - $r);
    return (string)base64_decode(strtr($d, '-_', '+/'));
}

function jwt_secret(): string { return env('JWT_SECRET', 'dev-only-change-me-jwt-secret'); }

function jwt_encode(array $claims, int $ttl): string {
    $now = time();
    $claims += ['iat' => $now, 'exp' => $now + $ttl, 'iss' => 'ibanking-auth'];
    $h = b64url_encode(json_encode(['alg' => 'HS256', 'typ' => 'JWT']));
    $p = b64url_encode(json_encode($claims, JSON_UNESCAPED_UNICODE));
    $s = b64url_encode(hash_hmac('sha256', "$h.$p", jwt_secret(), true));
    return "$h.$p.$s";
}

function jwt_decode(string $token): ?array {
    $parts = explode('.', $token);
    if (count($parts) !== 3) return null;
    [$h, $p, $s] = $parts;
    $header = json_decode(b64url_decode($h), true);
    if (($header['alg'] ?? '') !== 'HS256') return null;
    $expected = b64url_encode(hash_hmac('sha256', "$h.$p", jwt_secret(), true));
    if (!hash_equals($expected, $s)) return null;
    $claims = json_decode(b64url_decode($p), true);
    if (!is_array($claims) || ($claims['exp'] ?? 0) < time()) return null;
    return $claims;
}

/** Trả về claims của người dùng đang đăng nhập, hoặc ném 401. */
function require_user(): array {
    $auth = $_SERVER['HTTP_AUTHORIZATION'] ?? '';
    if (!preg_match('/^Bearer\s+(\S+)$/i', $auth, $m)) {
        throw new HttpError(401, 'UNAUTHORIZED', 'Thiếu access token (Authorization: Bearer ...)');
    }
    $claims = jwt_decode($m[1]);
    if ($claims === null) throw new HttpError(401, 'TOKEN_INVALID', 'Token không hợp lệ hoặc đã hết hạn');
    return $claims;
}

function require_admin(): array {
    $claims = require_user();
    if (($claims['role'] ?? '') !== 'ADMIN') throw new HttpError(403, 'FORBIDDEN', 'Chỉ quản trị viên được phép thực hiện');
    return $claims;
}

/** API nội bộ (service-to-service) — chỉ chấp nhận request có X-Internal-Key đúng. */
function require_internal(): void {
    $key = $_SERVER['HTTP_X_INTERNAL_KEY'] ?? '';
    if (!hash_equals(env('INTERNAL_API_KEY', 'dev-only-internal-key'), $key)) {
        throw new HttpError(403, 'INTERNAL_ONLY', 'Endpoint chỉ dành cho service nội bộ');
    }
}

/* ------------------------------------------------------------------ router */

final class Router {
    private array $routes = [];

    public function add(string $method, string $pattern, callable $handler): void {
        $regex = '#^' . preg_replace('#\{(\w+)\}#', '(?P<$1>[^/]+)', rtrim($pattern, '/')) . '/?$#';
        $this->routes[] = [$method, $regex, $handler];
    }

    public function dispatch(): void {
        $started = microtime(true);
        $method = $_SERVER['REQUEST_METHOD'];
        $path = parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH) ?: '/';

        header('Access-Control-Allow-Origin: *');
        header('Access-Control-Allow-Headers: Content-Type, Authorization, Idempotency-Key, X-Request-ID');
        header('Access-Control-Allow-Methods: GET, POST, PATCH, DELETE, OPTIONS');
        header('Access-Control-Expose-Headers: X-Request-ID');

        $status = 200;
        try {
            if ($method === 'OPTIONS') { http_response_code(204); return; }
            $allowed = [];
            foreach ($this->routes as [$m, $regex, $handler]) {
                if (!preg_match($regex, $path, $match)) continue;
                if ($m !== $method) { $allowed[] = $m; continue; }
                $params = array_filter($match, 'is_string', ARRAY_FILTER_USE_KEY);
                $handler(array_map('urldecode', $params));
                $status = http_response_code() ?: 200;
                return;
            }
            if ($allowed) {
                header('Allow: ' . implode(', ', array_unique($allowed)));
                throw new HttpError(405, 'METHOD_NOT_ALLOWED', 'Phương thức không được hỗ trợ');
            }
            throw new HttpError(404, 'NOT_FOUND', 'Không tìm thấy endpoint');
        } catch (HttpError $e) {
            $status = $e->httpStatus;
            send_error($e);
        } catch (PDOException $e) {
            $status = 500;
            log_json('error', 'db_error', ['error' => $e->getMessage(), 'sqlstate' => $e->getCode()]);
            send_error(new HttpError(500, 'DATABASE_ERROR', 'Lỗi cơ sở dữ liệu'));
        } catch (Throwable $e) {
            $status = 500;
            log_json('error', 'unhandled', ['error' => $e->getMessage(), 'trace' => $e->getTraceAsString()]);
            send_error(new HttpError(500, 'INTERNAL_ERROR', 'Lỗi hệ thống'));
        } finally {
            log_json('info', 'request', [
                'method' => $method, 'path' => $path, 'status' => $status,
                'duration_ms' => round((microtime(true) - $started) * 1000, 1),
            ]);
        }
    }
}
