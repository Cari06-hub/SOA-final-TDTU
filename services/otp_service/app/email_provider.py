"""Client gọi nhà cung cấp email bên thứ ba qua REST (Unit 19 + Unit 20).

* Ánh xạ model NỘI BỘ (OutgoingEmail) sang định dạng RIÊNG của nhà cung cấp, để đổi nhà cung cấp
  thì chỉ sửa file này, API của iBanking không đổi.
* Gửi kèm API key (đọc từ biến môi trường) và Idempotency-Key.
* Đặt timeout; tự thử lại khi lỗi mạng hoặc lỗi 5xx với CÙNG Idempotency-Key, nên dù lần trước
  thực ra đã thành công thì nhà cung cấp cũng không gửi trùng email.
* Chuẩn hoá lỗi của nhà cung cấp thành lỗi của hệ thống:

    Tình huống                         Mã trả về cho phía gọi
    ---------------------------------  ----------------------------------------
    Không kết nối được / quá thời gian 503 EMAIL_PROVIDER_UNAVAILABLE
    API key sai (401/403)              502 EMAIL_PROVIDER_AUTH_FAILED
    Bị giới hạn tần suất (429)         429 EMAIL_RATE_LIMITED (kèm retry_after)
    Lỗi phía nhà cung cấp (5xx)        502 EMAIL_PROVIDER_ERROR
    Phản hồi bất thường khác           502 EMAIL_PROVIDER_REJECTED
"""
import logging
import time
from dataclasses import dataclass, field

import httpx

from . import config
from .errors import ApiError

log = logging.getLogger("otp-service")


@dataclass
class OutgoingEmail:
    """Model nội bộ của iBanking cho một email cần gửi."""
    kind: str
    to: str
    subject: str
    text: str
    html: str | None = None
    ma_gd: str | None = None
    tags: dict[str, str] = field(default_factory=dict)


def to_provider_payload(email: OutgoingEmail) -> dict:
    """Ánh xạ model nội bộ -> request body theo tài liệu API của nhà cung cấp."""
    metadata = {"loai": email.kind, **email.tags}
    if email.ma_gd:
        metadata["ma_gd"] = email.ma_gd
    return {
        "from_address": config.MAIL_FROM,
        "to_address": email.to,
        "subject": email.subject,
        "text_body": email.text,
        "html_body": email.html,
        "metadata": metadata,
    }


def send(email: OutgoingEmail, idempotency_key: str) -> str:
    """Gửi email qua nhà cung cấp, trả về message id của nhà cung cấp. Lỗi -> ApiError."""
    headers = {"X-API-Key": config.EMAIL_PROVIDER_API_KEY, "Idempotency-Key": idempotency_key}
    payload = to_provider_payload(email)
    last_error: ApiError | None = None
    for attempt in range(1, config.EMAIL_PROVIDER_MAX_ATTEMPTS + 1):
        try:
            r = httpx.post(f"{config.EMAIL_PROVIDER_URL}/v1/emails", json=payload, headers=headers,
                           timeout=config.EMAIL_PROVIDER_TIMEOUT,
                           # Gọi trực tiếp trong mạng nội bộ: bỏ qua proxy hệ thống (HTTP(S)_PROXY/ALL_PROXY)
                           # mà Docker Desktop có thể tự gắn vào container.
                           trust_env=False)
        except httpx.RequestError as exc:
            log.warning("email_provider_unreachable attempt=%s error=%s", attempt, exc)
            last_error = ApiError(503, "EMAIL_PROVIDER_UNAVAILABLE",
                                  "Dịch vụ gửi email tạm thời không khả dụng, vui lòng thử lại sau")
        else:
            if r.status_code in (200, 201, 202):
                return r.json()["id"]
            if r.status_code in (401, 403):
                log.error("email_provider_auth_failed status=%s", r.status_code)
                raise ApiError(502, "EMAIL_PROVIDER_AUTH_FAILED", "Cấu hình kết nối dịch vụ email không hợp lệ")
            if r.status_code == 429:
                retry_after = int(r.headers.get("Retry-After", "60") or 60)
                raise ApiError(429, "EMAIL_RATE_LIMITED", "Hệ thống đang gửi quá nhiều email, vui lòng thử lại sau",
                               {"retry_after": retry_after})
            if r.status_code >= 500:
                log.warning("email_provider_error attempt=%s status=%s", attempt, r.status_code)
                last_error = ApiError(502, "EMAIL_PROVIDER_ERROR", "Dịch vụ gửi email gặp sự cố, vui lòng thử lại sau")
            else:
                log.error("email_provider_rejected status=%s body=%s", r.status_code, r.text[:300])
                raise ApiError(502, "EMAIL_PROVIDER_REJECTED", "Dịch vụ gửi email từ chối yêu cầu")
        if attempt < config.EMAIL_PROVIDER_MAX_ATTEMPTS:
            time.sleep(0.2 * attempt)
    raise last_error
