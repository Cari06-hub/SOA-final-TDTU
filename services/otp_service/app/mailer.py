"""Soạn email (OTP, xác nhận thanh toán), gửi qua nhà cung cấp email hoặc SMTP và ghi nhật ký vào db_otp."""
import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from . import config, email_provider
from .db import transaction
from .errors import ApiError

log = logging.getLogger("otp-service")


def _vnd(amount: float) -> str:
    return f"{amount:,.0f}".replace(",", ".") + " ₫"


def _layout(title: str, body_html: str) -> str:
    return f"""<!doctype html><html><body style="margin:0;background:#f3f5f9;font-family:Arial,Helvetica,sans-serif;color:#1d2433">
<table width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:32px 12px">
<table width="560" cellpadding="0" cellspacing="0" style="background:#fff;border-radius:12px;overflow:hidden">
<tr><td style="background:#0b3d91;color:#fff;padding:20px 28px;font-size:18px;font-weight:bold">iBanking TDTU · {title}</td></tr>
<tr><td style="padding:28px">{body_html}</td></tr>
<tr><td style="padding:16px 28px;background:#f8f9fc;color:#6b7385;font-size:12px">
Email tự động từ hệ thống thanh toán học phí. Vui lòng không trả lời email này.</td></tr>
</table></td></tr></table></body></html>"""


def _smtp_send(to: str, subject: str, text: str, html: str) -> None:
    msg = EmailMessage()
    msg["From"] = config.MAIL_FROM
    msg["To"] = to
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain="ibanking.local")
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")
    if config.SMTP_SSL:
        server = smtplib.SMTP_SSL(config.SMTP_HOST, config.SMTP_PORT, timeout=config.SMTP_TIMEOUT,
                                  context=ssl.create_default_context())
    else:
        server = smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=config.SMTP_TIMEOUT)
    with server:
        if config.SMTP_STARTTLS:
            server.starttls(context=ssl.create_default_context())
        if config.SMTP_USER:
            server.login(config.SMTP_USER, config.SMTP_PASSWORD)
        server.send_message(msg)


def _send(kind: str, ma_gd: str | None, to: str, subject: str, text: str, html: str, idempotency_key: str) -> None:
    """Ghi nhật ký (PENDING) -> gửi qua kênh đã cấu hình -> cập nhật trạng thái. Lỗi -> ApiError."""
    channel = "PROVIDER" if config.EMAIL_TRANSPORT == "provider" else "SMTP"
    with transaction() as cur:
        cur.execute(
            "INSERT INTO nhat_ky_email (loai, ma_gd, nguoi_nhan, tieu_de, kenh, trang_thai) "
            "VALUES (%s,%s,%s,%s,%s,'PENDING') RETURNING id",
            (kind, ma_gd, to, subject, channel),
        )
        log_id = cur.fetchone()["id"]
    try:
        if channel == "PROVIDER":
            message_id = email_provider.send(
                email_provider.OutgoingEmail(kind=kind, to=to, subject=subject, text=text, html=html, ma_gd=ma_gd,
                                             tags={"log_id": str(log_id)}),
                idempotency_key)
            with transaction() as cur:
                # Webhook có thể đã tới trước (DELIVERED/BOUNCED) -> chỉ chuyển PENDING -> QUEUED
                cur.execute(
                    "UPDATE nhat_ky_email SET ma_tham_chieu = %s, ngay_cap_nhat = NOW(), "
                    "trang_thai = CASE WHEN trang_thai = 'PENDING' THEN 'QUEUED' ELSE trang_thai END WHERE id = %s",
                    (message_id, log_id))
        else:
            try:
                _smtp_send(to, subject, text, html)
            except Exception as exc:  # noqa: BLE001
                raise ApiError(502, "EMAIL_SEND_FAILED", "Không gửi được email, vui lòng thử lại") from exc
            with transaction() as cur:
                cur.execute("UPDATE nhat_ky_email SET trang_thai = 'SENT', ngay_cap_nhat = NOW() WHERE id = %s",
                            (log_id,))
    except ApiError as err:
        cause = err.__cause__ or err
        log.error("email_send_failed kind=%s ma_gd=%s code=%s error=%s", kind, ma_gd, err.code, cause)
        with transaction() as cur:
            cur.execute("UPDATE nhat_ky_email SET trang_thai = 'FAILED', loi = %s, ngay_cap_nhat = NOW() WHERE id = %s",
                        (f"{err.code}: {cause}"[:500], log_id))
        raise


def send_otp_email(to: str, ma_gd: str, code: str, ho_ten: str | None, so_tien: float | None, mssv: str | None,
                   otp_id: int) -> None:
    minutes = config.OTP_TTL_SECONDS // 60
    subject = f"[iBanking] Mã OTP xác thực giao dịch {ma_gd}"
    detail = ""
    if so_tien is not None:
        detail = f"Giao dịch thanh toán học phí {('MSSV ' + mssv) if mssv else ''} số tiền {_vnd(so_tien)}."
    text = (f"Xin chào {ho_ten or ''},\n\nMã OTP của bạn là: {code}\n{detail}\n"
            f"Mã có hiệu lực trong {minutes} phút và chỉ dùng được 1 lần cho giao dịch {ma_gd}.\n"
            "Tuyệt đối không chia sẻ mã này cho bất kỳ ai.")
    html = _layout("Mã OTP", f"""
<p>Xin chào <b>{ho_ten or ''}</b>,</p>
<p>{detail}</p>
<p>Mã OTP xác thực giao dịch <b>{ma_gd}</b> của bạn là:</p>
<p style="font-size:34px;letter-spacing:10px;font-weight:bold;color:#0b3d91;margin:18px 0">{code}</p>
<p>Mã có hiệu lực trong <b>{minutes} phút</b> và chỉ sử dụng được <b>một lần</b>.</p>
<p style="color:#b42318">Tuyệt đối không chia sẻ mã OTP cho bất kỳ ai, kể cả nhân viên ngân hàng.</p>""")
    _send("OTP", ma_gd, to, subject, text, html, idempotency_key=f"OTP:{ma_gd}:{otp_id}")


def send_payment_success_email(p: dict) -> None:
    subject = f"[iBanking] Thanh toán học phí thành công - {p['ma_gd']}"
    rows = [
        ("Mã giao dịch", p["ma_gd"]),
        ("Thời gian", p.get("thoi_gian") or ""),
        ("MSSV", p["mssv"]),
        ("Sinh viên", p["ho_ten_sv"]),
        ("Học kỳ", p.get("hoc_ky") or ""),
        ("Số tiền", _vnd(p["so_tien"])),
        ("Số dư còn lại", _vnd(p["so_du_sau"]) if p.get("so_du_sau") is not None else ""),
    ]
    text = f"Xin chào {p['ho_ten']},\n\nGiao dịch thanh toán học phí đã thành công.\n" + "\n".join(f"{k}: {v}" for k, v in rows)
    table = "".join(
        f'<tr><td style="padding:8px 0;color:#6b7385">{k}</td><td style="padding:8px 0;text-align:right;font-weight:bold">{v}</td></tr>'
        for k, v in rows)
    html = _layout("Thanh toán thành công", f"""
<p>Xin chào <b>{p['ho_ten']}</b>,</p>
<p style="color:#067647;font-weight:bold;font-size:16px">✔ Giao dịch thanh toán học phí đã được thực hiện thành công.</p>
<table width="100%" style="border-top:1px solid #e4e7ec;margin-top:12px">{table}</table>""")
    _send("PAYMENT_SUCCESS", p["ma_gd"], p["email"], subject, text, html,
          idempotency_key=f"PAYMENT_SUCCESS:{p['ma_gd']}")
