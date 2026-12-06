"""Gửi email qua SMTP (Gmail, Mailpit, ...) và ghi nhật ký vào db_otp.nhat_ky_email."""
import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from . import config
from .db import transaction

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


def _send(kind: str, ma_gd: str | None, to: str, subject: str, text: str, html: str) -> None:
    msg = EmailMessage()
    msg["From"] = config.MAIL_FROM
    msg["To"] = to
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain="ibanking.local")
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")
    error = None
    try:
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
    except Exception as exc:  # noqa: BLE001 — ghi log rồi ném lại
        error = exc
        log.error("email_send_failed kind=%s ma_gd=%s error=%s", kind, ma_gd, exc)
    with transaction() as cur:
        cur.execute(
            "INSERT INTO nhat_ky_email (loai, ma_gd, nguoi_nhan, tieu_de, trang_thai, loi) VALUES (%s,%s,%s,%s,%s,%s)",
            (kind, ma_gd, to, subject, "FAILED" if error else "SENT", str(error) if error else None),
        )
    if error:
        raise error


def send_otp_email(to: str, ma_gd: str, code: str, ho_ten: str | None, so_tien: float | None, mssv: str | None) -> None:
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
    _send("OTP", ma_gd, to, subject, text, html)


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
    _send("PAYMENT_SUCCESS", p["ma_gd"], p["email"], subject, text, html)
