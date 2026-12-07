"""Cấu hình OTP/Notification Service — đọc từ biến môi trường (không hardcode bí mật)."""
import os


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


DB_DSN = (
    f"host={os.getenv('DB_HOST', 'localhost')} port={os.getenv('DB_PORT', '5432')} "
    f"dbname={os.getenv('DB_NAME', 'db_otp')} user={os.getenv('DB_USER', 'postgres')} "
    f"password={os.getenv('DB_PASSWORD', '123456')}"
)
INTERNAL_API_KEY = os.getenv("INTERNAL_API_KEY", "dev-only-internal-key")
OTP_PEPPER = os.getenv("OTP_PEPPER", "dev-only-otp-pepper")

OTP_LENGTH = 6
OTP_TTL_SECONDS = min(int(os.getenv("OTP_TTL_SECONDS", "300")), 300)  # đề bài: tối đa 5 phút
OTP_MAX_ATTEMPTS = int(os.getenv("OTP_MAX_ATTEMPTS", "5"))
OTP_RESEND_COOLDOWN_SECONDS = int(os.getenv("OTP_RESEND_COOLDOWN_SECONDS", "60"))

SMTP_HOST = os.getenv("SMTP_HOST", "localhost")
SMTP_PORT = int(os.getenv("SMTP_PORT", "1025"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_STARTTLS = _bool("SMTP_STARTTLS", False)
SMTP_SSL = _bool("SMTP_SSL", False)
SMTP_TIMEOUT = float(os.getenv("SMTP_TIMEOUT", "15"))
MAIL_FROM = os.getenv("MAIL_FROM", "iBanking TDTU <no-reply@ibanking.local>")

# --- Kênh gửi email ---
# "provider": gọi REST tới nhà cung cấp email bên thứ ba (Mock Email Provider) — mặc định khi chạy Docker.
# "smtp":     tự gửi qua SMTP như trước (Mailpit/Gmail).
EMAIL_TRANSPORT = os.getenv("EMAIL_TRANSPORT", "smtp").strip().lower()
EMAIL_PROVIDER_URL = os.getenv("EMAIL_PROVIDER_URL", "http://localhost:9000").rstrip("/")
EMAIL_PROVIDER_API_KEY = os.getenv("EMAIL_PROVIDER_API_KEY", "dev-only-provider-api-key")
EMAIL_PROVIDER_TIMEOUT = float(os.getenv("EMAIL_PROVIDER_TIMEOUT", "5"))
EMAIL_PROVIDER_MAX_ATTEMPTS = int(os.getenv("EMAIL_PROVIDER_MAX_ATTEMPTS", "3"))
EMAIL_WEBHOOK_SECRET = os.getenv("EMAIL_WEBHOOK_SECRET", "dev-only-webhook-secret")
EMAIL_WEBHOOK_TOLERANCE_SECONDS = int(os.getenv("EMAIL_WEBHOOK_TOLERANCE_SECONDS", "300"))

# --- JWT do Auth Service phát hành (HS256, dùng chung secret) ---
JWT_SECRET = os.getenv("JWT_SECRET", "dev-only-change-me-jwt-secret")
JWT_ALGORITHM = "HS256"
JWT_ISSUER = "ibanking-auth"
