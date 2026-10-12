from pydantic import BaseModel
from datetime import timedelta
from db_otp import db_otp
from psycopg2.extras import RealDictCursor
import smtplib
import random
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from fastapi import FastAPI,HTTPException
from fastapi.middleware.cors import CORSMiddleware
from datetime import datetime,timedelta
app = FastAPI()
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
    ma_gd : str
    email : str
    otp_input : str 

@app.post("/send-otp")
async def send_otp(req: SendOtpRequest):
    try: 
        otp_obj = otp_service()
        otp_code = otp_obj.generate_otp()
        otp_obj.import_otp_db(req.ma_gd, req.email, otp_code)
        otp_obj.send_otp(req.email, otp_code)

        return {"status": "success"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/verify-otp")
async def verify_otp(req: VerifyOtpRequest):
    try: 
        otp_generator = otp_service()
        if otp_generator.verify_otp(req.email, req.ma_gd, req.otp_input):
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




    def import_otp_db(self,ma_gd:str, email:str, otp:str):
        thoi_gian_het_han = datetime.now() + timedelta(minutes=5)
        self.cursor.execute("INSERT INTO PaymentOtp (ma_gd,email, otp_code,thoi_gian_het_han) VALUES (%s, %s,%s,%s)", (ma_gd,email, otp,thoi_gian_het_han))
        self.conn.commit()



    def get_otp_db(self, email,ma_gd):
        self.cursor.execute("SELECT otp_code,thoi_gian_het_han,da_su_dung FROM PaymentOtp WHERE ma_gd = %s and email = %s AND da_su_dung=FALSE ORDER BY id DESC LIMIT 1", (ma_gd, email,))
        return self.cursor.fetchone()


        
    def send_otp(self, email,otp):
        msg = MIMEMultipart()
        msg['From'] = f'Thanh toán học phí sinh viên <{self.sender_email}>'
        msg['To'] = email
        msg['Subject'] = 'Mã xác thực OTP thanh toán'
        msg.attach(MIMEText(f"Mã OTP của bạn là: {otp}", 'plain'))
        try:
            with smtplib.SMTP(self.smtp_server, self.smtp_port) as s:
                s.ehlo()
                s.starttls()
                s.ehlo ()
                s.login(self.sender_email, self.sender_password)
                s.sendmail(self.sender_email, email, msg.as_string())
                print(f"Da gui OTP den {email}: {otp}")
        except Exception as e:
            print(f"Loi khi gui OTP: {e}")




    def verify_otp(self, email, ma_gd,otp_input):
        self.cursor.execute("SELECT otp_code, thoi_gian_het_han,da_su_dung FROM PaymentOtp WHERE email = %s AND ma_gd = %s ORDER BY id DESC LIMIT 1 ", (email,ma_gd))
        otp_db = self.cursor.fetchone()
        print(f"DEBUG: Nhập={otp_input} | DB={otp_db['otp_code'] if otp_db else None}")
        print(f"DEBUG: Hết hạn={otp_db['thoi_gian_het_han']} | Hiện tại={datetime.now()}")
        
        if otp_input == otp_db['otp_code'] and otp_db['da_su_dung'] == False and otp_db['thoi_gian_het_han'] > datetime.now():
            self.cursor.execute("UPDATE PaymentOtp SET da_su_dung = TRUE WHERE email = %s AND ma_gd = %s ", (email,ma_gd))
            self.conn.commit()
            return True
        else:
            return False

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8003)

        
        



