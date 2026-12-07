"""MOCK EMAIL PROVIDER (port 9000) — giả lập một nhà cung cấp email bên thứ ba (kiểu SendGrid, Mailgun).

Dịch vụ này đứng NGOÀI hệ thống iBanking. OTP/Notification Service gọi nó qua REST như gọi
một API thương mại thật (Unit 20 - Integrating Third-Party Services):

  POST /v1/emails          Nhận yêu cầu gửi email (cần header X-API-Key, hỗ trợ Idempotency-Key)
  GET  /v1/emails/{id}     Xem trạng thái một email
  GET  /health

Các hành vi của một nhà cung cấp thật được mô phỏng lại:
  * API key sai            -> 401 Unauthorized
  * Gọi quá nhiều          -> 429 Too Many Requests (kèm Retry-After)
  * Idempotency-Key trùng  -> trả lại đúng kết quả cũ, KHÔNG gửi thêm email
  * Người nhận @fail.test  -> 500 (lỗi phía nhà cung cấp)
  * Người nhận @bounce.test-> nhận yêu cầu nhưng sau đó báo "email.bounced" qua webhook
  * Gửi xong               -> gọi WEBHOOK_URL với sự kiện "email.delivered" (ký HMAC-SHA256)

Email thật được chuyển tiếp sang SMTP (Mailpit khi demo, hoặc Gmail) để người dùng vẫn nhận được OTP.
"""
import hashlib
import hmac
import json
import logging
import os
import smtplib
import ssl
import threading
import time
import uuid
from collections import deque
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

import httpx
from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Response
from pydantic import BaseModel, Field

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("email-provider")


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


# ----------------------------------------------------------------------------- cấu hình (biến môi trường)
API_KEY = os.getenv("PROVIDER_API_KEY", "dev-only-provider-api-key")
RATE_LIMIT_PER_MINUTE = int(os.getenv("PROVIDER_RATE_LIMIT_PER_MINUTE", "120"))
WEBHOOK_URL = os.getenv("PROVIDER_WEBHOOK_URL", "")
WEBHOOK_SECRET = os.getenv("PROVIDER_WEBHOOK_SECRET", "dev-only-webhook-secret")
WEBHOOK_RETRIES = int(os.getenv("PROVIDER_WEBHOOK_RETRIES", "3"))
FAIL_DOMAIN = "@fail.test"
BOUNCE_DOMAIN = "@bounce.test"

SMTP_HOST = os.getenv("SMTP_HOST", "localhost")
SMTP_PORT = int(os.getenv("SMTP_PORT", "1025"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_STARTTLS = _bool("SMTP_STARTTLS", False)
SMTP_SSL = _bool("SMTP_SSL", False)
SMTP_TIMEOUT = float(os.getenv("SMTP_TIMEOUT", "15"))

app = FastAPI(
    title="Mock Email Provider",
    version="1.0.0",
    description="Nhà cung cấp email bên thứ ba (giả lập) dùng để minh hoạ tích hợp: API key, rate limit, "
                "idempotency và webhook.",
)


# ----------------------------------------------------------------------------- model riêng của nhà cung cấp
# Tên trường cố tình KHÁC với model nội bộ của iBanking: phía gọi phải tự ánh xạ (mapping).
class ProviderEmail(BaseModel):
    from_address: str = Field(max_length=200)
    to_address: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)
    subject: str = Field(max_length=255)
    text_body: str
    html_body: str | None = None
    metadata: dict[str, str] = Field(default_factory=dict)


# ----------------------------------------------------------------------------- trạng thái trong bộ nhớ
_lock = threading.Lock()
_calls: dict[str, deque] = {}             # api key -> thời điểm các lần gọi (cửa sổ trượt 60 giây)
_idempotency: dict[str, dict] = {}        # Idempotency-Key -> kết quả đã trả
_messages: dict[str, dict] = {}           # message id -> thông tin email


def _rate_limited(key: str) -> int:
    """Trả về số giây cần chờ nếu vượt giới hạn, 0 nếu còn được gọi."""
    now = time.monotonic()
    with _lock:
        q = _calls.setdefault(key, deque())
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= RATE_LIMIT_PER_MINUTE:
            return max(1, int(60 - (now - q[0])) + 1)
        q.append(now)
        return 0


def sign(body: bytes, timestamp: str) -> str:
    """Chữ ký webhook: HMAC-SHA256(secret, "<timestamp>.<body>")."""
    mac = hmac.new(WEBHOOK_SECRET.encode(), f"{timestamp}.".encode() + body, hashlib.sha256)
    return "sha256=" + mac.hexdigest()


def _smtp_send(email: ProviderEmail, message_id: str) -> None:
    msg = EmailMessage()
    msg["From"] = email.from_address
    msg["To"] = email.to_address
    msg["Subject"] = email.subject
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(idstring=message_id, domain="mock-provider.local")
    msg.set_content(email.text_body)
    if email.html_body:
        msg.add_alternative(email.html_body, subtype="html")
    if SMTP_SSL:
        server = smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=SMTP_TIMEOUT, context=ssl.create_default_context())
    else:
        server = smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=SMTP_TIMEOUT)
    with server:
        if SMTP_STARTTLS:
            server.starttls(context=ssl.create_default_context())
        if SMTP_USER:
            server.login(SMTP_USER, SMTP_PASSWORD)
        server.send_message(msg)


def _send_webhook(event: dict) -> None:
    """Gọi ngược (inbound với iBanking) tới WEBHOOK_URL, thử lại nếu lỗi mạng hoặc 5xx."""
    if not WEBHOOK_URL:
        return
    body = json.dumps(event, ensure_ascii=False).encode()
    for attempt in range(1, WEBHOOK_RETRIES + 1):
        ts = str(int(time.time()))
        headers = {"Content-Type": "application/json", "X-Webhook-Timestamp": ts,
                   "X-Webhook-Signature": sign(body, ts), "X-Webhook-Id": event["id"]}
        try:
            r = httpx.post(WEBHOOK_URL, content=body, headers=headers, timeout=5.0, trust_env=False)
            log.info(json.dumps({"msg": "webhook_sent", "event": event["type"], "message_id": event["data"]["id"],
                                 "status": r.status_code, "attempt": attempt}))
            if r.status_code < 500:
                return
        except httpx.RequestError as exc:
            log.warning(json.dumps({"msg": "webhook_failed", "attempt": attempt, "error": str(exc)}))
        time.sleep(0.5 * attempt)


def _deliver(message_id: str, email: ProviderEmail) -> None:
    """Chạy nền sau khi đã trả 202: gửi email rồi báo kết quả qua webhook."""
    if email.to_address.lower().endswith(BOUNCE_DOMAIN):
        status, reason = "bounced", "Hộp thư người nhận không tồn tại"
    else:
        try:
            _smtp_send(email, message_id)
            status, reason = "delivered", None
        except Exception as exc:  # noqa: BLE001
            status, reason = "failed", str(exc)
    with _lock:
        _messages[message_id].update(status=status, reason=reason)
    log.info(json.dumps({"msg": "email_" + status, "message_id": message_id, "to": email.to_address}))
    _send_webhook({
        "id": "evt_" + uuid.uuid4().hex[:16],
        "type": "email." + status,
        "created_at": int(time.time()),
        "data": {"id": message_id, "to": email.to_address, "metadata": email.metadata, "reason": reason},
    })


# ----------------------------------------------------------------------------- endpoints

@app.get("/health")
def health():
    return {"status": "UP", "service": "email-provider"}


@app.post("/v1/emails", status_code=202)
def send_email(
    email: ProviderEmail,
    background: BackgroundTasks,
    response: Response,
    x_api_key: str = Header(default=""),
    idempotency_key: str | None = Header(default=None, max_length=200),
):
    if not hmac.compare_digest(x_api_key, API_KEY):
        raise HTTPException(status_code=401, detail="Invalid API key")

    if idempotency_key:
        with _lock:
            previous = _idempotency.get(idempotency_key)
        if previous is not None:
            response.headers["Idempotent-Replayed"] = "true"
            return previous

    wait = _rate_limited(x_api_key)
    if wait:
        raise HTTPException(status_code=429, detail="Rate limit exceeded", headers={"Retry-After": str(wait)})

    if email.to_address.lower().endswith(FAIL_DOMAIN):
        raise HTTPException(status_code=500, detail="Provider internal error")

    message_id = "msg_" + uuid.uuid4().hex[:20]
    result = {"id": message_id, "status": "queued", "to": email.to_address}
    with _lock:
        if idempotency_key:
            # Hai request cùng key đến đồng thời: chỉ request đầu tiên được ghi nhận
            if idempotency_key in _idempotency:
                response.headers["Idempotent-Replayed"] = "true"
                return _idempotency[idempotency_key]
            _idempotency[idempotency_key] = result
        _messages[message_id] = {**result, "subject": email.subject, "metadata": email.metadata,
                                 "idempotency_key": idempotency_key, "reason": None}
    background.add_task(_deliver, message_id, email)
    return result


@app.get("/v1/emails/{message_id}")
def get_email(message_id: str, x_api_key: str = Header(default="")):
    if not hmac.compare_digest(x_api_key, API_KEY):
        raise HTTPException(status_code=401, detail="Invalid API key")
    with _lock:
        msg = _messages.get(message_id)
    if msg is None:
        raise HTTPException(status_code=404, detail="Email not found")
    return msg
