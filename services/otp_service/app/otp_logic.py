"""Nghiệp vụ OTP: sinh, băm, lưu, xác thực.

Bảo đảm theo đề bài:
  * gắn với 1 giao dịch (ma_gd)            -> cột ma_gd + unique index (ma_gd) WHERE ACTIVE
  * không trùng OTP đang hiệu lực khác      -> unique index (otp_hash) WHERE ACTIVE + sinh lại khi trùng
  * hiệu lực tối đa 5 phút                  -> het_han_luc = NOW() + 5', CHECK constraint trong DB
  * chỉ dùng thành công 1 lần               -> SELECT ... FOR UPDATE + chuyển trạng thái USED
"""
import hashlib
import hmac
import secrets

import psycopg2

from . import config
from .db import transaction
from .errors import ApiError


def generate_code() -> str:
    """Sinh OTP bằng CSPRNG (module secrets), không dùng random."""
    return f"{secrets.randbelow(10 ** config.OTP_LENGTH):0{config.OTP_LENGTH}d}"


def hash_code(code: str) -> str:
    return hmac.new(config.OTP_PEPPER.encode(), code.encode(), hashlib.sha256).hexdigest()


def issue_otp(ma_gd: str, email: str) -> dict:
    """Tạo OTP mới cho giao dịch (thu hồi OTP cũ). Trả về dict gồm mã gốc để gửi email."""
    with transaction() as cur:
        # Dọn các OTP đã quá hạn để chúng không còn chiếm chỗ trong unique index "ACTIVE"
        cur.execute("UPDATE ma_otp SET trang_thai = 'EXPIRED' WHERE trang_thai = 'ACTIVE' AND het_han_luc <= NOW()")
        cur.execute(
            """SELECT EXTRACT(EPOCH FROM (NOW() - ngay_tao))::int AS tuoi FROM ma_otp
               WHERE ma_gd = %s AND trang_thai = 'ACTIVE' FOR UPDATE""",
            (ma_gd,),
        )
        current = cur.fetchone()
        if current and current["tuoi"] < config.OTP_RESEND_COOLDOWN_SECONDS:
            wait = config.OTP_RESEND_COOLDOWN_SECONDS - current["tuoi"]
            raise ApiError(429, "OTP_RESEND_TOO_SOON", f"Vui lòng chờ {wait} giây trước khi gửi lại OTP",
                           {"retry_after_seconds": wait})
        cur.execute("UPDATE ma_otp SET trang_thai = 'REVOKED' WHERE ma_gd = %s AND trang_thai = 'ACTIVE'", (ma_gd,))

    for _ in range(20):
        code = generate_code()
        try:
            with transaction() as cur:
                cur.execute(
                    """INSERT INTO ma_otp (ma_gd, email, otp_hash, so_lan_sai_toi_da, het_han_luc)
                       VALUES (%s, %s, %s, %s, NOW() + make_interval(secs => %s))
                       RETURNING id, het_han_luc""",
                    (ma_gd, email, hash_code(code), config.OTP_MAX_ATTEMPTS, config.OTP_TTL_SECONDS),
                )
                row = cur.fetchone()
                return {"id": row["id"], "code": code, "het_han_luc": row["het_han_luc"]}
        except psycopg2.errors.UniqueViolation:
            # Trùng với 1 OTP đang hiệu lực của giao dịch khác -> sinh lại
            continue
    raise ApiError(503, "OTP_GENERATION_FAILED", "Không sinh được OTP duy nhất, vui lòng thử lại")


def revoke(otp_id: int) -> None:
    with transaction() as cur:
        cur.execute("UPDATE ma_otp SET trang_thai = 'REVOKED' WHERE id = %s AND trang_thai = 'ACTIVE'", (otp_id,))


def verify_otp(ma_gd: str, code: str) -> dict:
    """Xác thực OTP. Thành công đúng 1 lần; sai quá số lần cho phép thì khóa."""
    error: ApiError | None = None
    with transaction() as cur:
        cur.execute(
            """SELECT id, otp_hash, so_lan_sai, so_lan_sai_toi_da, het_han_luc, het_han_luc <= NOW() AS da_het_han
               FROM ma_otp WHERE ma_gd = %s AND trang_thai = 'ACTIVE' FOR UPDATE""",
            (ma_gd,),
        )
        otp = cur.fetchone()
        if otp is None:
            cur.execute("SELECT trang_thai FROM ma_otp WHERE ma_gd = %s ORDER BY id DESC LIMIT 1", (ma_gd,))
            last = cur.fetchone()
            if last is None:
                raise ApiError(404, "OTP_NOT_FOUND", "Giao dịch chưa được cấp OTP")
            raise {
                "USED": ApiError(409, "OTP_ALREADY_USED", "OTP đã được sử dụng"),
                "LOCKED": ApiError(423, "OTP_LOCKED", "OTP đã bị khóa do nhập sai quá số lần cho phép"),
            }.get(last["trang_thai"], ApiError(410, "OTP_EXPIRED", "OTP đã hết hạn, vui lòng yêu cầu mã mới"))

        if otp["da_het_han"]:
            cur.execute("UPDATE ma_otp SET trang_thai = 'EXPIRED' WHERE id = %s", (otp["id"],))
            error = ApiError(410, "OTP_EXPIRED", "OTP đã hết hạn, vui lòng yêu cầu mã mới")
        elif hmac.compare_digest(hash_code(code), otp["otp_hash"]):
            cur.execute("UPDATE ma_otp SET trang_thai = 'USED', ngay_su_dung = NOW() WHERE id = %s", (otp["id"],))
            return {"ma_gd": ma_gd, "valid": True}
        else:
            attempts = otp["so_lan_sai"] + 1
            remaining = otp["so_lan_sai_toi_da"] - attempts
            if remaining <= 0:
                cur.execute("UPDATE ma_otp SET so_lan_sai = %s, trang_thai = 'LOCKED' WHERE id = %s", (attempts, otp["id"]))
                error = ApiError(423, "OTP_LOCKED", "Nhập sai OTP quá số lần cho phép, giao dịch bị hủy")
            else:
                cur.execute("UPDATE ma_otp SET so_lan_sai = %s WHERE id = %s", (attempts, otp["id"]))
                error = ApiError(400, "OTP_INVALID", f"OTP không đúng, còn {remaining} lần thử",
                                 {"remaining_attempts": remaining})
    # transaction đã commit (lưu số lần sai / trạng thái) trước khi báo lỗi
    raise error
