"""OTP / NOTIFICATION SERVICE (port 8003) — sở hữu db_otp.

Chỉ có Internal API (Payment Service gọi, cần header X-Internal-Key):
  POST /internal/otp                          Sinh + gửi OTP qua email cho 1 giao dịch
  POST /internal/otp/verify                   Xác thực OTP (dùng 1 lần, có hạn, giới hạn số lần sai)
  POST /internal/notifications/payment-success Gửi email xác nhận thanh toán thành công
  GET  /health
"""
import json
import logging
import time
import uuid

from fastapi import Depends, FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import config, mailer, otp_logic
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


def _error(request: Request, status: int, code: str, message: str, details: dict | None = None) -> JSONResponse:
    err = {"code": code, "message": message}
    if details:
        err["details"] = details
    return JSONResponse(status_code=status, content={
        "status": "error", "error": err, "request_id": getattr(request.state, "request_id", None)})


@app.exception_handler(ApiError)
async def api_error_handler(request: Request, exc: ApiError):
    return _error(request, exc.http_status, exc.code, exc.message, exc.details)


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
        mailer.send_otp_email(req.email, req.ma_gd, otp["code"], req.ho_ten, req.so_tien, req.mssv)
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
    except Exception:
        raise ApiError(502, "EMAIL_SEND_FAILED", "Không gửi được email xác nhận")
    return {"status": "success", "message": "Đã gửi email xác nhận", "data": {"ma_gd": req.ma_gd}}
