<?php
/**
 * FEE SERVICE (port 8002) — sở hữu dữ liệu sinh viên & học phí (db_fee)
 *
 * Public API (qua API Gateway):
 *   GET    /api/v1/students/{mssv}        Tra cứu sinh viên + khoản học phí cần thanh toán
 *   GET    /api/v1/fees/{ma_hp}           Chi tiết 1 khoản học phí
 *   GET    /api/v1/students               [ADMIN] Danh sách sinh viên
 *   POST   /api/v1/students               [ADMIN] Thêm sinh viên
 *   PATCH  /api/v1/students/{mssv}        [ADMIN] Sửa sinh viên
 *   DELETE /api/v1/students/{mssv}        [ADMIN] Xóa sinh viên (khi chưa có học phí)
 *   GET    /api/v1/fees?mssv=&trang_thai= [ADMIN] Danh sách học phí
 *   POST   /api/v1/fees                   [ADMIN] Tạo khoản học phí
 *   PATCH  /api/v1/fees/{ma_hp}           [ADMIN] Sửa học phí (chỉ khi CHUA_THANH_TOAN)
 *   DELETE /api/v1/fees/{ma_hp}           [ADMIN] Xóa học phí (chỉ khi CHUA_THANH_TOAN)
 *
 * Internal API (Payment Service, cần X-Internal-Key):
 *   GET    /internal/fees/{ma_hp}
 *   POST   /internal/fees/{ma_hp}/hold     Giữ chỗ khoản học phí cho 1 giao dịch (có thời hạn)
 *   POST   /internal/fees/{ma_hp}/settle   Gạch nợ (chỉ giao dịch đang giữ chỗ mới gạch được)
 *   POST   /internal/fees/{ma_hp}/release  Nhả giữ chỗ (bù trừ Saga / hủy / hết hạn)
 */
declare(strict_types=1);
require __DIR__ . '/../lib/core.php';

const FEE_COLUMNS = "hp.ma_hp, hp.mssv, hp.hoc_ky, hp.noi_dung, hp.so_tien, hp.trang_thai, hp.ma_gd_giu_cho, hp.giu_cho_den,
                     hp.ma_gd_thanh_toan, hp.ngay_thanh_toan, hp.han_nop, hp.ngay_cap_nhat, sv.ho_ten AS ho_ten_sv,
                     (hp.trang_thai = 'DANG_XU_LY' AND hp.giu_cho_den > NOW()) AS dang_bi_giu";

/** Trạng thái "hiệu lực": giữ chỗ đã hết hạn được coi như chưa thanh toán. */
function present_fee(array $f, bool $internal = false): array {
    $effective = $f['trang_thai'];
    if ($effective === 'DANG_XU_LY' && !$f['dang_bi_giu']) $effective = 'CHUA_THANH_TOAN';
    $out = [
        'ma_hp' => $f['ma_hp'],
        'mssv' => $f['mssv'],
        'ho_ten_sv' => $f['ho_ten_sv'],
        'hoc_ky' => $f['hoc_ky'],
        'noi_dung' => $f['noi_dung'],
        'so_tien' => (float)$f['so_tien'],
        'trang_thai' => $effective,
        'han_nop' => $f['han_nop'],
        'ngay_thanh_toan' => $f['ngay_thanh_toan'],
    ];
    if ($internal) {
        $out += ['trang_thai_luu_tru' => $f['trang_thai'], 'ma_gd_giu_cho' => $f['ma_gd_giu_cho'],
                 'giu_cho_den' => $f['giu_cho_den'], 'ma_gd_thanh_toan' => $f['ma_gd_thanh_toan']];
    }
    return $out;
}

function load_fee(string $maHp): array {
    $st = db()->prepare('SELECT ' . FEE_COLUMNS . ' FROM hoc_phi hp JOIN sinh_vien sv ON sv.mssv = hp.mssv WHERE hp.ma_hp = ?');
    $st->execute([$maHp]);
    $f = $st->fetch();
    if (!$f) throw new HttpError(404, 'FEE_NOT_FOUND', 'Không tìm thấy khoản học phí');
    return $f;
}

function check_mssv(string $mssv): string {
    $mssv = strtoupper(trim($mssv));
    if (!preg_match('/^[0-9A-Z]{8,10}$/', $mssv)) throw new HttpError(400, 'INVALID_MSSV', 'MSSV không hợp lệ (8-10 ký tự chữ/số)');
    return $mssv;
}

function check_ma_hp(string $maHp): string {
    if (!preg_match('/^[A-Za-z0-9\-_]{3,40}$/', $maHp)) throw new HttpError(400, 'INVALID_FEE_ID', 'Mã học phí không hợp lệ');
    return $maHp;
}

$gdRule = ['ma_gd' => [true, fn($v) => is_string($v) && preg_match('/^[A-Za-z0-9\-]{4,40}$/', $v), 'Mã giao dịch không hợp lệ']];

$r = new Router();

$r->add('GET', '/health', function () {
    db()->query('SELECT 1');
    ok(['service' => 'fee-service', 'status' => 'UP']);
});

/* ============================== TRA CỨU ============================== */

$r->add('GET', '/api/v1/students/{mssv}', function ($p) {
    require_user();
    $mssv = check_mssv($p['mssv']);
    $st = db()->prepare('SELECT mssv, ho_ten, khoa FROM sinh_vien WHERE mssv = ?');
    $st->execute([$mssv]);
    $sv = $st->fetch();
    if (!$sv) throw new HttpError(404, 'STUDENT_NOT_FOUND', 'Không tìm thấy sinh viên có MSSV ' . $mssv);

    $st = db()->prepare('SELECT ' . FEE_COLUMNS . ' FROM hoc_phi hp JOIN sinh_vien sv ON sv.mssv = hp.mssv
                         WHERE hp.mssv = ? ORDER BY hp.han_nop NULLS LAST, hp.hoc_ky');
    $st->execute([$mssv]);
    $fees = array_map('present_fee', $st->fetchAll());
    $outstanding = array_values(array_filter($fees, fn($f) => $f['trang_thai'] !== 'DA_THANH_TOAN'));

    ok([
        'mssv' => $sv['mssv'],
        'ho_ten' => $sv['ho_ten'],
        'khoa' => $sv['khoa'],
        // Khoản cần thanh toán tiếp theo (hạn nộp sớm nhất). null = không còn nợ.
        'hoc_phi_can_thanh_toan' => $outstanding[0] ?? null,
        'tong_no' => array_sum(array_column($outstanding, 'so_tien')),
        'danh_sach_hoc_phi' => $fees,
    ]);
});

$r->add('GET', '/api/v1/fees/{ma_hp}', function ($p) {
    require_user();
    ok(present_fee(load_fee(check_ma_hp($p['ma_hp']))));
});

/* ============================== ADMIN: SINH VIÊN ============================== */

$r->add('GET', '/api/v1/students', function () {
    require_admin();
    ok(db()->query('SELECT mssv, ho_ten, khoa, ngay_tao FROM sinh_vien ORDER BY mssv')->fetchAll());
});

$r->add('POST', '/api/v1/students', function () {
    require_admin();
    $in = validate(json_body(), [
        'mssv' => [true, fn($v) => is_string($v) && preg_match('/^[0-9A-Z]{8,10}$/', strtoupper($v)), '8-10 ký tự chữ/số'],
        'ho_ten' => [true, fn($v) => is_string($v) && mb_strlen(trim($v)) >= 2 && mb_strlen($v) <= 100, '2-100 ký tự'],
        'khoa' => [false, fn($v) => is_string($v) && mb_strlen($v) <= 100, 'Tối đa 100 ký tự'],
    ]);
    try {
        $st = db()->prepare('INSERT INTO sinh_vien (mssv, ho_ten, khoa) VALUES (?, ?, ?) RETURNING mssv, ho_ten, khoa, ngay_tao');
        $st->execute([strtoupper($in['mssv']), trim($in['ho_ten']), $in['khoa'] ?? 'Công nghệ thông tin']);
    } catch (PDOException $e) {
        if ($e->getCode() === '23505') throw new HttpError(409, 'STUDENT_EXISTS', 'MSSV đã tồn tại');
        throw $e;
    }
    ok($st->fetch(), 201, 'Đã thêm sinh viên');
});

$r->add('PATCH', '/api/v1/students/{mssv}', function ($p) {
    require_admin();
    $mssv = check_mssv($p['mssv']);
    $in = validate(json_body(), [
        'ho_ten' => [false, fn($v) => is_string($v) && mb_strlen(trim($v)) >= 2 && mb_strlen($v) <= 100, '2-100 ký tự'],
        'khoa' => [false, fn($v) => is_string($v) && mb_strlen($v) <= 100, 'Tối đa 100 ký tự'],
    ]);
    $st = db()->prepare('UPDATE sinh_vien SET ho_ten = COALESCE(?, ho_ten), khoa = COALESCE(?, khoa) WHERE mssv = ?
                         RETURNING mssv, ho_ten, khoa, ngay_tao');
    $st->execute([isset($in['ho_ten']) ? trim($in['ho_ten']) : null, $in['khoa'] ?? null, $mssv]);
    $row = $st->fetch();
    if (!$row) throw new HttpError(404, 'STUDENT_NOT_FOUND', 'Không tìm thấy sinh viên');
    ok($row, 200, 'Đã cập nhật sinh viên');
});

$r->add('DELETE', '/api/v1/students/{mssv}', function ($p) {
    require_admin();
    $mssv = check_mssv($p['mssv']);
    try {
        $st = db()->prepare('DELETE FROM sinh_vien WHERE mssv = ?');
        $st->execute([$mssv]);
    } catch (PDOException $e) {
        if ($e->getCode() === '23503') throw new HttpError(409, 'STUDENT_HAS_FEES', 'Sinh viên đã có học phí, không thể xóa');
        throw $e;
    }
    if ($st->rowCount() === 0) throw new HttpError(404, 'STUDENT_NOT_FOUND', 'Không tìm thấy sinh viên');
    ok(null, 200, 'Đã xóa sinh viên');
});

/* ============================== ADMIN: HỌC PHÍ ============================== */

$r->add('GET', '/api/v1/fees', function () {
    require_admin();
    $where = []; $vals = [];
    if (!empty($_GET['mssv'])) { $where[] = 'hp.mssv = ?'; $vals[] = check_mssv($_GET['mssv']); }
    if (!empty($_GET['trang_thai'])) { $where[] = 'hp.trang_thai = ?'; $vals[] = $_GET['trang_thai']; }
    $sql = 'SELECT ' . FEE_COLUMNS . ' FROM hoc_phi hp JOIN sinh_vien sv ON sv.mssv = hp.mssv'
         . ($where ? ' WHERE ' . implode(' AND ', $where) : '') . ' ORDER BY hp.mssv, hp.hoc_ky';
    $st = db()->prepare($sql);
    $st->execute($vals);
    ok(array_map(fn($f) => present_fee($f, true), $st->fetchAll()));
});

$feeRules = [
    'mssv' => [true, fn($v) => is_string($v) && preg_match('/^[0-9A-Z]{8,10}$/', strtoupper($v)), '8-10 ký tự chữ/số'],
    'hoc_ky' => [true, fn($v) => is_string($v) && preg_match('/^[A-Za-z0-9\-]{2,20}$/', $v), 'VD: HK1-2026-2027'],
    'so_tien' => [true, fn($v) => is_money($v) && (float)$v > 0, 'Số tiền phải > 0'],
    'noi_dung' => [false, fn($v) => is_string($v) && mb_strlen($v) <= 200, 'Tối đa 200 ký tự'],
    'han_nop' => [false, fn($v) => is_string($v) && preg_match('/^\d{4}-\d{2}-\d{2}$/', $v), 'Định dạng YYYY-MM-DD'],
    'ma_hp' => [false, fn($v) => is_string($v) && preg_match('/^[A-Za-z0-9\-_]{3,40}$/', $v), 'Mã học phí không hợp lệ'],
];

$r->add('POST', '/api/v1/fees', function () use ($feeRules) {
    require_admin();
    $in = validate(json_body(), $feeRules);
    $mssv = strtoupper($in['mssv']);
    $maHp = $in['ma_hp'] ?? sprintf('HP-%s-%s', $mssv, $in['hoc_ky']);
    try {
        $st = db()->prepare('INSERT INTO hoc_phi (ma_hp, mssv, hoc_ky, noi_dung, so_tien, han_nop) VALUES (?, ?, ?, ?, ?, ?)');
        $st->execute([$maHp, $mssv, $in['hoc_ky'], $in['noi_dung'] ?? ('Học phí ' . $in['hoc_ky']), money_str($in['so_tien']), $in['han_nop'] ?? null]);
    } catch (PDOException $e) {
        if ($e->getCode() === '23505') throw new HttpError(409, 'FEE_EXISTS', 'Khoản học phí đã tồn tại (trùng mã hoặc trùng học kỳ)');
        if ($e->getCode() === '23503') throw new HttpError(422, 'STUDENT_NOT_FOUND', 'MSSV chưa tồn tại');
        throw $e;
    }
    ok(present_fee(load_fee($maHp), true), 201, 'Đã tạo học phí');
});

$r->add('PATCH', '/api/v1/fees/{ma_hp}', function ($p) use ($feeRules) {
    require_admin();
    $maHp = check_ma_hp($p['ma_hp']);
    $in = validate(json_body(), [
        'so_tien' => [false, $feeRules['so_tien'][1], $feeRules['so_tien'][2]],
        'noi_dung' => [false, $feeRules['noi_dung'][1], $feeRules['noi_dung'][2]],
        'han_nop' => [false, $feeRules['han_nop'][1], $feeRules['han_nop'][2]],
    ]);
    $st = db()->prepare("UPDATE hoc_phi SET so_tien = COALESCE(?, so_tien), noi_dung = COALESCE(?, noi_dung),
                                han_nop = COALESCE(?::date, han_nop), ngay_cap_nhat = NOW()
                         WHERE ma_hp = ? AND trang_thai = 'CHUA_THANH_TOAN'");
    $st->execute([isset($in['so_tien']) ? money_str($in['so_tien']) : null, $in['noi_dung'] ?? null, $in['han_nop'] ?? null, $maHp]);
    if ($st->rowCount() === 0) {
        load_fee($maHp); // 404 nếu không tồn tại
        throw new HttpError(409, 'FEE_NOT_EDITABLE', 'Chỉ sửa được học phí chưa thanh toán và không đang xử lý');
    }
    ok(present_fee(load_fee($maHp), true), 200, 'Đã cập nhật học phí');
});

$r->add('DELETE', '/api/v1/fees/{ma_hp}', function ($p) {
    require_admin();
    $maHp = check_ma_hp($p['ma_hp']);
    $st = db()->prepare("DELETE FROM hoc_phi WHERE ma_hp = ? AND trang_thai = 'CHUA_THANH_TOAN'");
    $st->execute([$maHp]);
    if ($st->rowCount() === 0) {
        load_fee($maHp);
        throw new HttpError(409, 'FEE_NOT_DELETABLE', 'Chỉ xóa được học phí chưa thanh toán');
    }
    ok(null, 200, 'Đã xóa học phí');
});

/* ============================== INTERNAL ============================== */

$r->add('GET', '/internal/fees/{ma_hp}', function ($p) {
    require_internal();
    ok(present_fee(load_fee(check_ma_hp($p['ma_hp'])), true));
});

/**
 * GIỮ CHỖ — giải quyết tình huống "nhiều tài khoản cùng thanh toán một khoản học phí".
 * Một câu UPDATE có điều kiện là thao tác nguyên tử: PostgreSQL khóa dòng, request đến sau
 * phải chờ rồi đánh giá lại điều kiện WHERE trên dữ liệu mới -> chỉ đúng 1 giao dịch giữ chỗ thành công.
 */
$r->add('POST', '/internal/fees/{ma_hp}/hold', function ($p) use ($gdRule) {
    require_internal();
    $maHp = check_ma_hp($p['ma_hp']);
    $in = validate(json_body(), $gdRule + [
        'ttl_seconds' => [false, fn($v) => is_int($v) && $v >= 30 && $v <= 900, '30-900 giây'],
    ]);
    $ttl = $in['ttl_seconds'] ?? 360;
    $st = db()->prepare("UPDATE hoc_phi
                            SET trang_thai = 'DANG_XU_LY', ma_gd_giu_cho = :gd,
                                giu_cho_den = NOW() + make_interval(secs => :ttl), ngay_cap_nhat = NOW()
                          WHERE ma_hp = :hp
                            AND (trang_thai = 'CHUA_THANH_TOAN'
                                 OR (trang_thai = 'DANG_XU_LY' AND (giu_cho_den < NOW() OR ma_gd_giu_cho = :gd)))");
    $st->execute([':gd' => $in['ma_gd'], ':ttl' => $ttl, ':hp' => $maHp]);
    $fee = load_fee($maHp);
    if ($st->rowCount() === 1) {
        log_json('info', 'fee_hold', ['ma_hp' => $maHp, 'ma_gd' => $in['ma_gd']]);
        ok(present_fee($fee, true), 200, 'Đã giữ chỗ học phí');
        return;
    }
    if ($fee['trang_thai'] === 'DA_THANH_TOAN') throw new HttpError(409, 'FEE_ALREADY_PAID', 'Học phí đã được thanh toán');
    log_json('info', 'fee_hold_conflict', ['ma_hp' => $maHp, 'ma_gd' => $in['ma_gd'], 'holder' => $fee['ma_gd_giu_cho']]);
    throw new HttpError(409, 'FEE_LOCKED', 'Học phí đang được một giao dịch khác xử lý, vui lòng thử lại sau',
        ['giu_cho_den' => $fee['giu_cho_den']]);
});

$r->add('POST', '/internal/fees/{ma_hp}/settle', function ($p) use ($gdRule) {
    require_internal();
    $maHp = check_ma_hp($p['ma_hp']);
    $in = validate(json_body(), $gdRule);
    $st = db()->prepare("UPDATE hoc_phi
                            SET trang_thai = 'DA_THANH_TOAN', ma_gd_thanh_toan = :gd, ngay_thanh_toan = NOW(),
                                ma_gd_giu_cho = NULL, giu_cho_den = NULL, ngay_cap_nhat = NOW()
                          WHERE ma_hp = :hp AND trang_thai = 'DANG_XU_LY' AND ma_gd_giu_cho = :gd");
    $st->execute([':gd' => $in['ma_gd'], ':hp' => $maHp]);
    $fee = load_fee($maHp);
    if ($st->rowCount() === 1 || $fee['ma_gd_thanh_toan'] === $in['ma_gd']) {
        log_json('info', 'fee_settled', ['ma_hp' => $maHp, 'ma_gd' => $in['ma_gd']]);
        ok(present_fee($fee, true), 200, 'Đã gạch nợ học phí');
        return;
    }
    if ($fee['trang_thai'] === 'DA_THANH_TOAN') throw new HttpError(409, 'FEE_ALREADY_PAID', 'Học phí đã được thanh toán bởi giao dịch khác');
    throw new HttpError(409, 'FEE_HOLD_LOST', 'Giao dịch không còn giữ chỗ khoản học phí này');
});

$r->add('POST', '/internal/fees/{ma_hp}/release', function ($p) use ($gdRule) {
    require_internal();
    $maHp = check_ma_hp($p['ma_hp']);
    $in = validate(json_body(), $gdRule);
    $st = db()->prepare("UPDATE hoc_phi SET trang_thai = 'CHUA_THANH_TOAN', ma_gd_giu_cho = NULL, giu_cho_den = NULL, ngay_cap_nhat = NOW()
                          WHERE ma_hp = ? AND trang_thai = 'DANG_XU_LY' AND ma_gd_giu_cho = ?");
    $st->execute([$maHp, $in['ma_gd']]);
    ok(['ma_hp' => $maHp, 'released' => $st->rowCount() === 1]);
});

$r->dispatch();
