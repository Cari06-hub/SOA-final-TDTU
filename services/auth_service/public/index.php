<?php
/**
 * AUTH SERVICE (port 8001) — sở hữu dữ liệu tài khoản & số dư (db_auth)
 *
 * Public API (qua API Gateway):
 *   POST   /api/v1/auth/login                 Đăng nhập, trả JWT
 *   GET    /api/v1/users/me                   Thông tin + số dư người đang đăng nhập
 *   GET    /api/v1/users/me/balance-history   Biến động số dư của người đang đăng nhập
 *   GET    /api/v1/users                      [ADMIN] Danh sách tài khoản
 *   POST   /api/v1/users                      [ADMIN] Tạo tài khoản
 *   GET    /api/v1/users/{id}                 [ADMIN] Chi tiết tài khoản
 *   PATCH  /api/v1/users/{id}                 [ADMIN] Cập nhật tài khoản / nạp số dư
 *   DELETE /api/v1/users/{id}                 [ADMIN] Xóa tài khoản (khi chưa phát sinh giao dịch)
 *
 * Internal API (chỉ Payment Service gọi, cần X-Internal-Key):
 *   GET    /internal/accounts/{id}            Hồ sơ người nộp tiền
 *   POST   /internal/accounts/{id}/debit      Trừ tiền (idempotent theo ma_gd)
 *   POST   /internal/accounts/{id}/refund     Hoàn tiền bù trừ Saga (idempotent theo ma_gd)
 */
declare(strict_types=1);
require __DIR__ . '/../lib/core.php';

const USER_COLUMNS = 'id, username, ho_ten, sdt, email, so_du_kha_dung, vai_tro, ngay_tao, ngay_cap_nhat';

function present_user(array $u): array {
    return [
        'id' => (int)$u['id'],
        'username' => $u['username'],
        'ho_ten' => $u['ho_ten'],
        'sdt' => $u['sdt'],
        'email' => $u['email'],
        'so_du_kha_dung' => (float)$u['so_du_kha_dung'],
        'vai_tro' => $u['vai_tro'],
        'ngay_tao' => $u['ngay_tao'] ?? null,
        'ngay_cap_nhat' => $u['ngay_cap_nhat'] ?? null,
    ];
}

function find_user(int $id): array {
    $st = db()->prepare('SELECT ' . USER_COLUMNS . ' FROM tai_khoan WHERE id = ?');
    $st->execute([$id]);
    $u = $st->fetch();
    if (!$u) throw new HttpError(404, 'USER_NOT_FOUND', 'Không tìm thấy tài khoản');
    return $u;
}

function user_id_param(array $p): int {
    if (!ctype_digit($p['id'])) throw new HttpError(400, 'INVALID_ID', 'ID tài khoản không hợp lệ');
    return (int)$p['id'];
}

$userRules = [
    'username' => [true, fn($v) => is_string($v) && preg_match('/^[A-Za-z0-9_.]{3,50}$/', $v), '3-50 ký tự chữ, số, _ .'],
    'password' => [true, fn($v) => is_string($v) && strlen($v) >= 6 && strlen($v) <= 72, 'Tối thiểu 6 ký tự'],
    'ho_ten'   => [true, fn($v) => is_string($v) && mb_strlen(trim($v)) >= 2 && mb_strlen($v) <= 100, 'Họ tên 2-100 ký tự'],
    'sdt'      => [true, fn($v) => is_string($v) && preg_match('/^0[0-9]{9,10}$/', $v), 'Số điện thoại 10-11 số, bắt đầu bằng 0'],
    'email'    => [true, fn($v) => is_string($v) && filter_var($v, FILTER_VALIDATE_EMAIL) && strlen($v) <= 100, 'Email không hợp lệ'],
    'so_du_kha_dung' => [false, fn($v) => is_money($v), 'Số tiền không hợp lệ (>= 0, tối đa 2 chữ số thập phân)'],
    'vai_tro'  => [false, fn($v) => in_array($v, ['USER', 'ADMIN'], true), 'USER hoặc ADMIN'],
];

$r = new Router();

$r->add('GET', '/health', function () {
    db()->query('SELECT 1');
    ok(['service' => 'auth-service', 'status' => 'UP']);
});

/* ============================== AUTH ============================== */

$r->add('POST', '/api/v1/auth/login', function () {
    $in = validate(json_body(), [
        'username' => [true, fn($v) => is_string($v) && strlen($v) <= 50, 'Không hợp lệ'],
        'password' => [true, fn($v) => is_string($v) && strlen($v) <= 72, 'Không hợp lệ'],
    ]);
    $st = db()->prepare('SELECT ' . USER_COLUMNS . ', password_hash FROM tai_khoan WHERE lower(username) = lower(?)');
    $st->execute([trim($in['username'])]);
    $u = $st->fetch();
    if (!$u || !password_verify($in['password'], $u['password_hash'])) {
        log_json('warning', 'login_failed', ['username' => $in['username']]);
        throw new HttpError(401, 'INVALID_CREDENTIALS', 'Sai tên đăng nhập hoặc mật khẩu');
    }
    $ttl = (int)env('JWT_TTL_SECONDS', '7200');
    $token = jwt_encode([
        'sub' => (int)$u['id'], 'username' => $u['username'], 'name' => $u['ho_ten'], 'role' => $u['vai_tro'], 'email' => $u['email'],
    ], $ttl);
    ok(['access_token' => $token, 'token_type' => 'Bearer', 'expires_in' => $ttl, 'user' => present_user($u)],
        200, 'Đăng nhập thành công');
});

/* ============================== USER (self) ============================== */

$r->add('GET', '/api/v1/users/me', function () {
    $me = require_user();
    ok(present_user(find_user((int)$me['sub'])));
});

$r->add('GET', '/api/v1/users/me/balance-history', function () {
    $me = require_user();
    $st = db()->prepare('SELECT ma_gd, loai, so_tien, so_du_truoc, so_du_sau, ngay_tao FROM bien_dong_so_du
                         WHERE tai_khoan_id = ? ORDER BY id DESC LIMIT 100');
    $st->execute([(int)$me['sub']]);
    ok(array_map(fn($x) => [
        'ma_gd' => $x['ma_gd'], 'loai' => $x['loai'], 'so_tien' => (float)$x['so_tien'],
        'so_du_truoc' => (float)$x['so_du_truoc'], 'so_du_sau' => (float)$x['so_du_sau'], 'ngay_tao' => $x['ngay_tao'],
    ], $st->fetchAll()));
});

/* ============================== ADMIN CRUD ============================== */

$r->add('GET', '/api/v1/users', function () {
    require_admin();
    $rows = db()->query('SELECT ' . USER_COLUMNS . ' FROM tai_khoan ORDER BY id')->fetchAll();
    ok(array_map('present_user', $rows));
});

$r->add('POST', '/api/v1/users', function () use ($userRules) {
    require_admin();
    $in = validate(json_body(), $userRules);
    try {
        $st = db()->prepare('INSERT INTO tai_khoan (username, password_hash, ho_ten, sdt, email, so_du_kha_dung, vai_tro)
                             VALUES (?, ?, ?, ?, ?, ?, ?) RETURNING ' . USER_COLUMNS);
        $st->execute([
            $in['username'], password_hash($in['password'], PASSWORD_BCRYPT), trim($in['ho_ten']), $in['sdt'],
            strtolower($in['email']), money_str($in['so_du_kha_dung'] ?? 0), $in['vai_tro'] ?? 'USER',
        ]);
    } catch (PDOException $e) {
        if ($e->getCode() === '23505') throw new HttpError(409, 'USER_EXISTS', 'Username hoặc email đã tồn tại');
        throw $e;
    }
    ok(present_user($st->fetch()), 201, 'Tạo tài khoản thành công');
});

$r->add('GET', '/api/v1/users/{id}', function ($p) {
    require_admin();
    ok(present_user(find_user(user_id_param($p))));
});

$r->add('PATCH', '/api/v1/users/{id}', function ($p) use ($userRules) {
    require_admin();
    $id = user_id_param($p);
    $in = json_body();
    $rules = array_map(fn($rule) => [false, $rule[1], $rule[2]], $userRules);
    validate($in, $rules);
    $map = ['username' => 'username', 'ho_ten' => 'ho_ten', 'sdt' => 'sdt', 'email' => 'email',
            'so_du_kha_dung' => 'so_du_kha_dung', 'vai_tro' => 'vai_tro'];
    $sets = []; $vals = [];
    foreach ($map as $field => $col) {
        if (!array_key_exists($field, $in)) continue;
        $sets[] = "$col = ?";
        $vals[] = $field === 'so_du_kha_dung' ? money_str($in[$field]) : ($field === 'email' ? strtolower($in[$field]) : $in[$field]);
    }
    if (isset($in['password'])) { $sets[] = 'password_hash = ?'; $vals[] = password_hash($in['password'], PASSWORD_BCRYPT); }
    if (!$sets) throw new HttpError(422, 'VALIDATION_ERROR', 'Không có trường nào để cập nhật');
    $vals[] = $id;
    try {
        $st = db()->prepare('UPDATE tai_khoan SET ' . implode(', ', $sets) . ', ngay_cap_nhat = NOW() WHERE id = ? RETURNING ' . USER_COLUMNS);
        $st->execute($vals);
    } catch (PDOException $e) {
        if ($e->getCode() === '23505') throw new HttpError(409, 'USER_EXISTS', 'Username hoặc email đã tồn tại');
        throw $e;
    }
    $u = $st->fetch();
    if (!$u) throw new HttpError(404, 'USER_NOT_FOUND', 'Không tìm thấy tài khoản');
    ok(present_user($u), 200, 'Cập nhật thành công');
});

$r->add('DELETE', '/api/v1/users/{id}', function ($p) {
    $me = require_admin();
    $id = user_id_param($p);
    if ($id === (int)$me['sub']) throw new HttpError(409, 'CANNOT_DELETE_SELF', 'Không thể tự xóa tài khoản đang đăng nhập');
    try {
        $st = db()->prepare('DELETE FROM tai_khoan WHERE id = ?');
        $st->execute([$id]);
    } catch (PDOException $e) {
        if ($e->getCode() === '23503') throw new HttpError(409, 'USER_HAS_TRANSACTIONS', 'Tài khoản đã phát sinh giao dịch, không thể xóa');
        throw $e;
    }
    if ($st->rowCount() === 0) throw new HttpError(404, 'USER_NOT_FOUND', 'Không tìm thấy tài khoản');
    ok(null, 200, 'Đã xóa tài khoản');
});

/* ============================== INTERNAL ============================== */

$r->add('GET', '/internal/accounts/{id}', function ($p) {
    require_internal();
    ok(present_user(find_user(user_id_param($p))));
});

$ledgerRules = [
    'ma_gd' => [true, fn($v) => is_string($v) && preg_match('/^[A-Za-z0-9\-]{4,40}$/', $v), 'Mã giao dịch không hợp lệ'],
    'amount' => [true, fn($v) => is_money($v) && (float)$v > 0, 'Số tiền phải > 0'],
];

/**
 * TRỪ TIỀN — giải quyết tình huống "nhiều giao dịch đồng thời trên cùng một tài khoản".
 *  1. SELECT ... FOR UPDATE khóa dòng tài khoản: các giao dịch khác trên cùng tài khoản phải chờ.
 *  2. Kiểm tra idempotency trong sổ cái: ma_gd đã trừ rồi thì trả lại kết quả cũ, không trừ lần 2.
 *  3. UPDATE có điều kiện so_du >= amount + CHECK(so_du >= 0) ở DB: không thể chi vượt số dư.
 */
$r->add('POST', '/internal/accounts/{id}/debit', function ($p) use ($ledgerRules) {
    require_internal();
    $id = user_id_param($p);
    $in = validate(json_body(), $ledgerRules);
    $amount = money_str($in['amount']);

    $result = in_transaction(function (PDO $pdo) use ($id, $in, $amount) {
        $st = $pdo->prepare('SELECT id, so_du_kha_dung FROM tai_khoan WHERE id = ? FOR UPDATE');
        $st->execute([$id]);
        $acc = $st->fetch();
        if (!$acc) throw new HttpError(404, 'USER_NOT_FOUND', 'Không tìm thấy tài khoản');

        $st = $pdo->prepare("SELECT so_tien, so_du_sau FROM bien_dong_so_du WHERE ma_gd = ? AND loai = 'DEBIT'");
        $st->execute([$in['ma_gd']]);
        if ($prev = $st->fetch()) {
            return ['ma_gd' => $in['ma_gd'], 'so_tien' => (float)$prev['so_tien'], 'so_du_sau' => (float)$prev['so_du_sau'], 'idempotent_replay' => true];
        }

        $st = $pdo->prepare('UPDATE tai_khoan SET so_du_kha_dung = so_du_kha_dung - :amt, ngay_cap_nhat = NOW()
                             WHERE id = :id AND so_du_kha_dung >= :amt RETURNING so_du_kha_dung');
        $st->execute([':amt' => $amount, ':id' => $id]);
        $after = $st->fetchColumn();
        if ($after === false) {
            throw new HttpError(422, 'INSUFFICIENT_BALANCE', 'Số dư khả dụng không đủ', [
                'so_du_kha_dung' => (float)$acc['so_du_kha_dung'], 'so_tien_can' => (float)$amount,
            ]);
        }
        $st = $pdo->prepare("INSERT INTO bien_dong_so_du (tai_khoan_id, ma_gd, loai, so_tien, so_du_truoc, so_du_sau)
                             VALUES (?, ?, 'DEBIT', ?, ?, ?)");
        $st->execute([$id, $in['ma_gd'], $amount, $acc['so_du_kha_dung'], $after]);
        return ['ma_gd' => $in['ma_gd'], 'so_tien' => (float)$amount, 'so_du_sau' => (float)$after, 'idempotent_replay' => false];
    });
    log_json('info', 'debit', $result + ['account_id' => $id]);
    ok($result);
});

/**
 * HOÀN TIỀN — bước bù trừ (compensation) của Saga.
 * Chỉ hoàn đúng số tiền của bút toán DEBIT cùng ma_gd, và chỉ hoàn 1 lần (UNIQUE(ma_gd, loai)).
 */
$r->add('POST', '/internal/accounts/{id}/refund', function ($p) {
    require_internal();
    $id = user_id_param($p);
    $in = validate(json_body(), [
        'ma_gd' => [true, fn($v) => is_string($v) && preg_match('/^[A-Za-z0-9\-]{4,40}$/', $v), 'Mã giao dịch không hợp lệ'],
    ]);
    $result = in_transaction(function (PDO $pdo) use ($id, $in) {
        $st = $pdo->prepare('SELECT so_du_kha_dung FROM tai_khoan WHERE id = ? FOR UPDATE');
        $st->execute([$id]);
        $balance = $st->fetchColumn();
        if ($balance === false) throw new HttpError(404, 'USER_NOT_FOUND', 'Không tìm thấy tài khoản');

        $st = $pdo->prepare('SELECT loai, so_tien, so_du_sau FROM bien_dong_so_du WHERE ma_gd = ? AND tai_khoan_id = ?');
        $st->execute([$in['ma_gd'], $id]);
        $entries = [];
        foreach ($st->fetchAll() as $e) $entries[$e['loai']] = $e;

        if (!isset($entries['DEBIT'])) {
            return ['ma_gd' => $in['ma_gd'], 'refunded' => false, 'reason' => 'NO_DEBIT', 'so_du_sau' => (float)$balance];
        }
        if (isset($entries['REFUND'])) {
            return ['ma_gd' => $in['ma_gd'], 'refunded' => true, 'idempotent_replay' => true, 'so_du_sau' => (float)$entries['REFUND']['so_du_sau']];
        }
        $amount = $entries['DEBIT']['so_tien'];
        $st = $pdo->prepare('UPDATE tai_khoan SET so_du_kha_dung = so_du_kha_dung + ?, ngay_cap_nhat = NOW() WHERE id = ? RETURNING so_du_kha_dung');
        $st->execute([$amount, $id]);
        $after = $st->fetchColumn();
        $st = $pdo->prepare("INSERT INTO bien_dong_so_du (tai_khoan_id, ma_gd, loai, so_tien, so_du_truoc, so_du_sau)
                             VALUES (?, ?, 'REFUND', ?, ?, ?)");
        $st->execute([$id, $in['ma_gd'], $amount, $balance, $after]);
        return ['ma_gd' => $in['ma_gd'], 'refunded' => true, 'idempotent_replay' => false, 'so_tien' => (float)$amount, 'so_du_sau' => (float)$after];
    });
    log_json('info', 'refund', $result + ['account_id' => $id]);
    ok($result);
});

$r->dispatch();
