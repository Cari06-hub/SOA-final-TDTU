import psycopg2
from psycopg2.extras import RealDictCursor

DB_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "dbname": "db_otp",
    "user": "postgres",
    "password": "5432"
}

class db_otp:
    def __init__(self):
        self.conn = self.get_connection()
        self.cursor = self.conn.cursor(cursor_factory=RealDictCursor)

    @staticmethod
    def get_connection():
        try:
            conn = psycopg2.connect(**DB_CONFIG)
            return conn
        except Exception as e:
            print(f"LỖI KẾT NỐI DB THẬT SỰ: {e}")
            raise e
