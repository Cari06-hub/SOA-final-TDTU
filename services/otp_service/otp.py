from pydantic import BaseModel
from datetime import timedelta
from db_otp import db_otp
from psycopg2.extras import RealDictCursor
import smtplib
import random
import hmac
import hashlib
import base64
import json
import time
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from datetime import datetime, timedelta

JWT_SECRET = "GK_KTHDV_JWT_SECRET_2024"

def _b64url_decode(s: str) -> bytes:
    s += "=" * (4 - len(s) % 4)
    return base64.urlsafe_b64decode(s)

def verify_jwt_token(credentials: HTTPAuthorizationCredentials = Depends(HTTPBearer())) -> dict:
    token = credentials.credentials
    try:
        parts = token.split(".")
        if len(parts) != 3:
            raise ValueError("Sai định dạng token")
        header, payload_b64, sig = parts
        expected_sig = base64.urlsafe_b64encode(
            hmac.new(JWT_SECRET.encode(), f"{header}.{payload_b64}".encode(), hashlib.sha256).digest()
        ).rstrip(b"=").decode()
        if not hmac.compare_digest(expected_sig, sig):
            raise ValueError("Chữ ký không hợp lệ")
        payload = json.loads(_b64url_decode(payload_b64))
        if payload.get("exp", 0) < int(time.time()):
            raise ValueError("Token đã hết hạn")
        return payload
    except Exception as e:
        raise HTTPException(status_code=401, detail=f"Token không hợp lệ: {str(e)}")

app = FastAPI(
    title="OTP Service API",
    description="Microservice gửi và xác thực OTP cho hệ thống thanh toán học phí",
    version="1.0.0",
)
app.add_middleware(CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class SendOtpRequest(BaseModel):
    ma_gd: str
    email: str

class VerifyOtpRequest(BaseModel):
    ma_gd: str
    otp_input: str

@app.post("/send-otp", summary="Gửi mã OTP qua email", tags=["OTP"])
async def send_otp(req: SendOtpRequest, current_user: dict = Depends(verify_jwt_token)):
    try:
        otp_obj = otp_service()
        otp_code = otp_obj.generate_unique_otp()
        otp_obj.import_otp_db(req.ma_gd, req.email, otp_code)
        otp_obj.send_otp(req.email, otp_code)
        return {"status": "success"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/verify-otp", summary="Xác thực mã OTP", tags=["OTP"])
async def verify_otp(req: VerifyOtpRequest, current_user: dict = Depends(verify_jwt_token)):
    try:
        otp_generator = otp_service()
        if otp_generator.verify_otp(req.ma_gd, req.otp_input):
            return {"status": "success"}
        else:
            return {"status": "fail"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


class otp_service:
    sender_email = "huyhoang130306@gmail.com"
    sender_password = "sblz jpqs mpyh ajvr"
    smtp_server = 'smtp.gmail.com'
    smtp_port = 587

    def __init__(self):
        self.conn = db_otp.get_connection()
        self.cursor = self.conn.cursor(cursor_factory=RealDictCursor)

    def generate_otp(self):
        return "".join([str(random.randint(0, 9)) for _ in range(6)])

    def generate_unique_otp(self) -> str:
        """Sinh OTP 6 số, đảm bảo không trùng với OTP đang còn hiệu lực của giao dịch khác."""
        max_attempts = 20
        for _ in range(max_attempts):
            candidate = self.generate_otp()
            # Kiểm tra xem candidate có đang tồn tại trong DB với da_su_dung=FALSE và chưa hết hạn không
            self.cursor.execute(
                "SELECT COUNT(*) as cnt FROM PaymentOtp WHERE otp_code = %s AND da_su_dung = FALSE AND thoi_gian_het_han > NOW()",
                (candidate,)
            )
            row = self.cursor.fetchone()
            if row['cnt'] == 0:
                return candidate
        # Nếu sau 20 lần vẫn trùng (rất hiếm), dùng OTP cuối cùng sinh được
        return candidate

    def import_otp_db(self, ma_gd: str, email: str, otp: str):
        # Vô hiệu hóa các OTP cũ của cùng giao dịch này (nếu gửi lại)
        self.cursor.execute(
            "UPDATE PaymentOtp SET da_su_dung = TRUE WHERE ma_gd = %s AND da_su_dung = FALSE",
            (ma_gd,)
        )
        thoi_gian_het_han = datetime.now() + timedelta(minutes=5)
        self.cursor.execute(
            "INSERT INTO PaymentOtp (ma_gd, email, otp_code, thoi_gian_het_han) VALUES (%s, %s, %s, %s)",
            (ma_gd, email, otp, thoi_gian_het_han)
        )
        self.conn.commit()

    def get_otp_db(self, email, ma_gd):
        self.cursor.execute(
            "SELECT otp_code, thoi_gian_het_han, da_su_dung FROM PaymentOtp WHERE ma_gd = %s AND email = %s AND da_su_dung=FALSE ORDER BY id DESC LIMIT 1",
            (ma_gd, email,)
        )
        return self.cursor.fetchone()

    def send_otp(self, email, otp):
        msg = MIMEMultipart()
        msg['From'] = f'Thanh toán học phí sinh viên <{self.sender_email}>'
        msg['To'] = email
        msg['Subject'] = 'Mã xác thực OTP thanh toán'
        body = f"""
Xin chào,

Mã OTP xác nhận thanh toán học phí của bạn là:

    {otp}

Mã có hiệu lực trong 5 phút. Vui lòng không chia sẻ mã này với bất kỳ ai.

Trân trọng,
Hệ thống Thanh toán học phí TDTU
        """
        msg.attach(MIMEText(body, 'plain'))
        try:
            with smtplib.SMTP(self.smtp_server, self.smtp_port) as s:
                s.ehlo()
                s.starttls()
                s.ehlo()
                s.login(self.sender_email, self.sender_password)
                s.sendmail(self.sender_email, email, msg.as_string())
                print(f"Da gui OTP den {email}: {otp}")
        except Exception as e:
            print(f"Loi khi gui OTP: {e}")

    def send_confirmation_email(self, email: str, ma_gd: str, so_tien: float, ma_hp: str):
        """Gửi email xác nhận sau khi giao dịch thành công."""
        msg = MIMEMultipart()
        msg['From'] = f'Thanh toán học phí sinh viên <{self.sender_email}>'
        msg['To'] = email
        msg['Subject'] = '[THÀNH CÔNG] Xác nhận thanh toán học phí'
        body = f"""
Xin chào,

Giao dịch thanh toán học phí của bạn đã được thực hiện THÀNH CÔNG.

Chi tiết giao dịch:
  - Mã giao dịch : {ma_gd}
  - Mã học phí  : {ma_hp}
  - Số tiền     : {'{:,.0f}'.format(so_tien)} VNĐ
  - Thời gian   : {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}

Cảm ơn bạn đã sử dụng dịch vụ.

Trân trọng,
Hệ thống Thanh toán học phí TDTU
        """
        msg.attach(MIMEText(body, 'plain'))
        try:
            with smtplib.SMTP(self.smtp_server, self.smtp_port) as s:
                s.ehlo()
                s.starttls()
                s.ehlo()
                s.login(self.sender_email, self.sender_password)
                s.sendmail(self.sender_email, email, msg.as_string())
                print(f"Da gui email xac nhan den {email}")
        except Exception as e:
            print(f"Loi khi gui email xac nhan: {e}")

    def verify_otp(self, ma_gd: str, otp_input: str):
        self.cursor.execute(
            "SELECT otp_code, thoi_gian_het_han, da_su_dung FROM PaymentOtp WHERE ma_gd = %s ORDER BY id DESC LIMIT 1",
            (ma_gd,)
        )
        otp_db = self.cursor.fetchone()

        if otp_db is None:
            print(f"DEBUG: No OTP record found for transaction {ma_gd}")
            return False

        now = datetime.now()
        print(f"DEBUG: OTP record found for transaction {ma_gd}; now={now}")

        if otp_input == otp_db['otp_code'] and otp_db['da_su_dung'] == False and otp_db['thoi_gian_het_han'] > now:
            self.cursor.execute("UPDATE PaymentOtp SET da_su_dung = TRUE WHERE ma_gd = %s", (ma_gd,))
            self.conn.commit()
            return True
        else:
            return False


# Endpoint gửi email xác nhận (được gọi bởi payment_service sau khi thanh toán thành công)
class ConfirmEmailRequest(BaseModel):
    email: str
    ma_gd: str
    so_tien: float
    ma_hp: str

@app.post("/send-confirmation", summary="Gửi email xác nhận giao dịch thành công", tags=["OTP"])
async def send_confirmation(req: ConfirmEmailRequest, current_user: dict = Depends(verify_jwt_token)):
    try:
        otp_obj = otp_service()
        otp_obj.send_confirmation_email(req.email, req.ma_gd, req.so_tien, req.ma_hp)
        return {"status": "success", "message": "Email xác nhận đã được gửi"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8003)
