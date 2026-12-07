"""OTP / NOTIFICATION SERVICE (port 8003) — sở hữu db_otp.

Internal API (Payment Service gọi, cần header X-Internal-Key):
  POST /internal/otp                          Sinh + gửi OTP qua email cho 1 giao dịch
  POST /internal/otp/verify                   Xác thực OTP (dùng 1 lần, có hạn, giới hạn số lần sai)
  POST /internal/notifications/payment-success Gửi email xác nhận thanh toán thành công

Public API (qua API Gateway, cần JWT do Auth Service phát hành):
  GET  /api/v1/notifications/me               Nhật ký email của người dùng đang đăng nhập
  GET  /api/v1/notifications                  Nhật ký email toàn hệ thống (chỉ ADMIN)
  GET  /api/v1/notifications/stats            Thống kê email theo trạng thái (chỉ ADMIN)

Webhook (nhà cung cấp email gọi vào, xác thực bằng chữ ký HMAC):
  POST /webhooks/email-provider               Nhận sự kiện email.delivered / email.bounced / email.failed

  GET  /health
"""
import hashlib
import hmac
import json
import logging
import time
import uuid
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import config, mailer, otp_logic
from .security import CurrentUser, get_current_admin, get_current_user
from .db import transaction
from .errors import ApiError

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("otp-service")

app = FastAPI(
    title="OTP / Notification Service",
    version="2.0.0",
    description="Sinh, gửi và xác thực OTP; gửi email thông báo. Chỉ dành cho service nội bộ.",
)

MA_GD_PATTERN = r"^[A-Za-z0-9\-]{4,40}$"
EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


# ----------------------------------------------------------------------------- middleware & errors

@app.middleware("http")
async def request_logging(request: Request, call_next):
    rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
    request.state.request_id = rid
    started = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Request-ID"] = rid
    log.info(json.dumps({
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "level": "info", "service": "otp-service", "request_id": rid,
        "msg": "request", "method": request.method, "path": request.url.path, "status": response.status_code,
        "duration_ms": round((time.perf_counter() - started) * 1000, 1)}, ensure_ascii=False))
    return response


def _error(request: Request, status: int, code: str, message: str, details: dict | None = None,
           headers: dict | None = None) -> JSONResponse:
    err = {"code": code, "message": message}
    if details:
        err["details"] = details
    return JSONResponse(status_code=status, headers=headers, content={
        "status": "error", "error": err, "request_id": getattr(request.state, "request_id", None)})


@app.exception_handler(ApiError)
async def api_error_handler(request: Request, exc: ApiError):
    headers = dict(exc.headers)
    if exc.http_status == 429 and "retry_after" in exc.details:
        headers.setdefault("Retry-After", str(exc.details["retry_after"]))
    return _error(request, exc.http_status, exc.code, exc.message, exc.details, headers or None)


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    details = {".".join(str(x) for x in e["loc"][1:]) or "body": e["msg"] for e in exc.errors()}
    return _error(request, 422, "VALIDATION_ERROR", "Dữ liệu không hợp lệ", details)


@app.exception_handler(Exception)
async def unhandled_handler(request: Request, exc: Exception):
    log.exception("unhandled error")
    return _error(request, 500, "INTERNAL_ERROR", "Lỗi hệ thống")


def require_internal(x_internal_key: str = Header(default="")):
    import hmac
    if not hmac.compare_digest(x_internal_key, config.INTERNAL_API_KEY):
        raise ApiError(403, "INTERNAL_ONLY", "Endpoint chỉ dành cho service nội bộ")


# ----------------------------------------------------------------------------- models

class IssueOtpRequest(BaseModel):
    ma_gd: str = Field(pattern=MA_GD_PATTERN)
    email: str = Field(pattern=EMAIL_PATTERN, max_length=100)
    ho_ten: str | None = Field(default=None, max_length=100)
    so_tien: float | None = Field(default=None, gt=0)
    mssv: str | None = Field(default=None, max_length=10)


class VerifyOtpRequest(BaseModel):
    ma_gd: str = Field(pattern=MA_GD_PATTERN)
    otp: str = Field(pattern=r"^\d{6}$")


class PaymentSuccessRequest(BaseModel):
    ma_gd: str = Field(pattern=MA_GD_PATTERN)
    email: str = Field(pattern=EMAIL_PATTERN, max_length=100)
    ho_ten: str
    mssv: str
    ho_ten_sv: str
    hoc_ky: str | None = None
    so_tien: float = Field(gt=0)
    so_du_sau: float | None = None
    thoi_gian: str | None = None


# ----------------------------------------------------------------------------- routes

@app.get("/health", tags=["System"])
def health():
    with transaction() as cur:
        cur.execute("SELECT 1")
    return {"status": "success", "data": {"service": "otp-service", "status": "UP"}}


@app.post("/internal/otp", status_code=201, tags=["OTP"], dependencies=[Depends(require_internal)])
def issue_otp(req: IssueOtpRequest):
    otp = otp_logic.issue_otp(req.ma_gd, req.email)
    try:
        mailer.send_otp_email(req.email, req.ma_gd, otp["code"], req.ho_ten, req.so_tien, req.mssv, otp["id"])
    except ApiError:
        otp_logic.revoke(otp["id"])  # email không đi được -> OTP vô hiệu, Payment Service sẽ bù trừ
        raise
    except Exception:
        otp_logic.revoke(otp["id"])
        raise ApiError(502, "EMAIL_SEND_FAILED", "Không gửi được email OTP, vui lòng thử lại")
    return {"status": "success", "message": "Đã gửi OTP tới email", "data": {
        "ma_gd": req.ma_gd,
        "email": req.email,
        "het_han_luc": otp["het_han_luc"].isoformat(),
        "ttl_seconds": config.OTP_TTL_SECONDS,
        "resend_after_seconds": config.OTP_RESEND_COOLDOWN_SECONDS,
        "max_attempts": config.OTP_MAX_ATTEMPTS,
    }}


@app.post("/internal/otp/verify", tags=["OTP"], dependencies=[Depends(require_internal)])
def verify_otp(req: VerifyOtpRequest):
    return {"status": "success", "message": "OTP hợp lệ", "data": otp_logic.verify_otp(req.ma_gd, req.otp)}


@app.post("/internal/notifications/payment-success", tags=["Notification"], dependencies=[Depends(require_internal)])
def payment_success(req: PaymentSuccessRequest):
    try:
        mailer.send_payment_success_email(req.model_dump())
    except ApiError:
        raise
    except Exception:
        raise ApiError(502, "EMAIL_SEND_FAILED", "Không gửi được email xác nhận")
    return {"status": "success", "message": "Đã gửi email xác nhận", "data": {"ma_gd": req.ma_gd}}


# ----------------------------------------------------------------------------- public API (JWT)

EMAIL_STATUSES = ("PENDING", "QUEUED", "SENT", "DELIVERED", "BOUNCED", "FAILED")
_LOG_COLUMNS = ("id, loai, ma_gd, nguoi_nhan, tieu_de, kenh, trang_thai, ma_tham_chieu, loi, "
                "ngay_tao, ngay_cap_nhat")


def _present_log(row: dict, include_error: bool) -> dict:
    item = {k: row[k] for k in ("id", "loai", "ma_gd", "nguoi_nhan", "tieu_de", "kenh", "trang_thai")}
    item["ngay_tao"] = row["ngay_tao"].isoformat()
    item["ngay_cap_nhat"] = row["ngay_cap_nhat"].isoformat() if row["ngay_cap_nhat"] else None
    if include_error:
        item["ma_tham_chieu"] = row["ma_tham_chieu"]
        item["loi"] = row["loi"]
    return item


@app.get("/api/v1/notifications/me", tags=["Notification"])
def my_notifications(user: Annotated[CurrentUser, Depends(get_current_user)],
                     limit: Annotated[int, Query(ge=1, le=100)] = 20):
    """Các email hệ thống đã gửi cho người dùng đang đăng nhập (OTP, xác nhận thanh toán)."""
    if not user.email:
        return {"status": "success", "data": []}
    with transaction() as cur:
        cur.execute(f"SELECT {_LOG_COLUMNS} FROM nhat_ky_email WHERE lower(nguoi_nhan) = lower(%s) "
                    "ORDER BY id DESC LIMIT %s", (user.email, limit))
        rows = cur.fetchall()
    return {"status": "success", "data": [_present_log(r, include_error=False) for r in rows]}


@app.get("/api/v1/notifications", tags=["Notification"])
def all_notifications(_: Annotated[CurrentUser, Depends(get_current_admin)],
                      trang_thai: Annotated[Literal[EMAIL_STATUSES] | None, Query()] = None,
                      ma_gd: Annotated[str | None, Query(pattern=MA_GD_PATTERN)] = None,
                      limit: Annotated[int, Query(ge=1, le=200)] = 50):
    """Nhật ký email toàn hệ thống, lọc theo trạng thái hoặc mã giao dịch. Chỉ ADMIN."""
    where, params = [], []
    if trang_thai:
        where.append("trang_thai = %s")
        params.append(trang_thai)
    if ma_gd:
        where.append("ma_gd = %s")
        params.append(ma_gd)
    sql = f"SELECT {_LOG_COLUMNS} FROM nhat_ky_email"
    if where:
        sql += " WHERE " + " AND ".join(where)
    with transaction() as cur:
        cur.execute(sql + " ORDER BY id DESC LIMIT %s", (*params, limit))
        rows = cur.fetchall()
    return {"status": "success", "data": [_present_log(r, include_error=True) for r in rows]}


@app.get("/api/v1/notifications/stats", tags=["Notification"])
def notification_stats(_: Annotated[CurrentUser, Depends(get_current_admin)]):
    """Số email theo từng trạng thái và từng kênh gửi. Chỉ ADMIN."""
    with transaction() as cur:
        cur.execute("SELECT kenh, trang_thai, COUNT(*) AS so_luong FROM nhat_ky_email GROUP BY kenh, trang_thai")
        rows = cur.fetchall()
    by_status = {s: 0 for s in EMAIL_STATUSES}
    by_channel: dict[str, int] = {}
    for r in rows:
        by_status[r["trang_thai"]] += r["so_luong"]
        by_channel[r["kenh"]] = by_channel.get(r["kenh"], 0) + r["so_luong"]
    return {"status": "success", "data": {"tong": sum(by_status.values()), "theo_trang_thai": by_status,
                                          "theo_kenh": by_channel, "kenh_hien_tai": config.EMAIL_TRANSPORT.upper()}}


# ----------------------------------------------------------------------------- webhook (inbound)

WEBHOOK_EVENTS = {"email.delivered": "DELIVERED", "email.bounced": "BOUNCED", "email.failed": "FAILED"}


def verify_webhook_signature(body: bytes, timestamp: str, signature: str) -> None:
    """Chữ ký = "sha256=" + HMAC-SHA256(secret, "<timestamp>.<body>"); timestamp chống phát lại (replay)."""
    try:
        age = abs(time.time() - int(timestamp))
    except ValueError:
        raise ApiError(401, "INVALID_SIGNATURE", "Thiếu hoặc sai X-Webhook-Timestamp")
    if age > config.EMAIL_WEBHOOK_TOLERANCE_SECONDS:
        raise ApiError(401, "INVALID_SIGNATURE", "Webhook đã quá hạn")
    expected = "sha256=" + hmac.new(config.EMAIL_WEBHOOK_SECRET.encode(), f"{timestamp}.".encode() + body,
                                    hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise ApiError(401, "INVALID_SIGNATURE", "Chữ ký webhook không hợp lệ")


@app.post("/webhooks/email-provider", tags=["Webhook"])
async def email_provider_webhook(request: Request,
                                 x_webhook_timestamp: str = Header(default=""),
                                 x_webhook_signature: str = Header(default="")):
    """Nhà cung cấp email báo kết quả gửi. Xử lý idempotent: cùng một event id chỉ được áp dụng 1 lần."""
    body = await request.body()
    verify_webhook_signature(body, x_webhook_timestamp, x_webhook_signature)
    try:
        event = json.loads(body)
        event_id, event_type, data = str(event["id"]), str(event["type"]), event["data"]
        message_id = str(data["id"])
    except (ValueError, KeyError, TypeError):
        raise ApiError(400, "INVALID_EVENT", "Sự kiện webhook không đúng định dạng")
    new_status = WEBHOOK_EVENTS.get(event_type)
    log_id = str((data.get("metadata") or {}).get("log_id", ""))
    with transaction() as cur:
        cur.execute("INSERT INTO su_kien_webhook (event_id, loai, ma_tham_chieu) VALUES (%s,%s,%s) "
                    "ON CONFLICT (event_id) DO NOTHING RETURNING event_id", (event_id[:64], event_type[:30], message_id[:64]))
        if cur.fetchone() is None:
            return {"status": "success", "message": "Sự kiện đã được xử lý trước đó", "data": {"duplicate": True}}
        if new_status is None:
            return {"status": "success", "message": "Bỏ qua loại sự kiện không hỗ trợ", "data": {"ignored": True}}
        cur.execute(
            "UPDATE nhat_ky_email SET trang_thai = %s, ma_tham_chieu = COALESCE(ma_tham_chieu, %s), "
            "loi = COALESCE(%s, loi), ngay_cap_nhat = NOW() "
            "WHERE (ma_tham_chieu = %s OR (%s <> '' AND id::text = %s)) RETURNING id, ma_gd, loai",
            (new_status, message_id, data.get("reason"), message_id, log_id, log_id))
        row = cur.fetchone()
    log.info(json.dumps({"msg": "webhook_applied", "event": event_type, "message_id": message_id,
                         "log_id": row["id"] if row else None, "status": new_status}, ensure_ascii=False))
    return {"status": "success", "message": "Đã cập nhật trạng thái email",
            "data": {"matched": row is not None, "trang_thai": new_status}}
