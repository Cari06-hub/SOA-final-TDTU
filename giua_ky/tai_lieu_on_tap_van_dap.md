# 📚 TÀI LIỆU ÔN TẬP VẤN ĐÁP - MÔN KIẾN TRÚC HƯỚNG DỊCH VỤ (KTHDV)

*(Cập nhật theo toàn bộ mã nguồn mới nhất: RESTful API v1, Compensating Transaction, Regex API Gateway)*

> [!IMPORTANT]
> Tài liệu này được biên soạn và cập nhật dựa trên **100% mã nguồn thực tế** của project. Bao gồm: FastAPI cơ bản & nâng cao (CRUD + Validation + SQLAlchemy), Kiến trúc Microservices (PHP, Python, Java), API Gateway (Routing Regex RESTful v1), Xử lý Giao dịch phân tán (Compensating Transaction / Hoàn tiền) và bộ câu hỏi vấn đáp có đáp án chi tiết.

---

## 📋 MỤC LỤC

1. [Tổng quan kiến trúc Microservices &amp; Polyglot](#1-tổng-quan-kiến-trúc-microservices--polyglot)
2. [FastAPI cơ bản - CRUD trong Memory (books (1).py)](#2-fastapi-cơ-bản---crud-trong-memory-books-1py)
3. [FastAPI nâng cao - Validation &amp; Schema (books.py)](#3-fastapi-nâng-cao---validation--schema-bookspy)
4. [FastAPI + SQLAlchemy + SQLite (Nhom2_Book)](#4-fastapi--sqlalchemy--sqlite-nhom2_book)
5. [API Gateway Pattern &amp; RESTful URL Rewriting (gateway.py)](#5-api-gateway-pattern--restful-url-rewriting-gatewaypy)
6. [Auth Service: Đăng nhập, Trừ tiền &amp; Hoàn tiền (PHP)](#6-auth-service-đăng-nhập-trừ-tiền--hoàn-tiền-php)
   - 6.4. [🧠 CHUYÊN ĐỀ LÝ THUYẾT: Tại sao cần refund_balance &amp; Giao dịch bù trừ (Saga Pattern)](#64--chuyên-đề-lý-thuyết-sâu-tại-sao-cần-refund_balance-rất-quan-trọng-khi-vấn-đáp)
7. [Fee Service: Tra cứu &amp; Row-Level Locking (PHP)](#7-fee-service-tra-cứu--row-level-locking-php)
8. [OTP Service: Sinh mã, Email SMTP &amp; Xác thực (Python)](#8-otp-service-sinh-mã-email-smtp--xác-thực-python)
9. [Payment Service &amp; Giao dịch phân tán (Java)](#9-payment-service--giao-dịch-phân-tán-java)
10. [Database Design &amp; Nguyên tắc Database per Service](#10-database-design--nguyên-tắc-database-per-service)
11. [Giao tiếp liên dịch vụ &amp; Cơ chế Bù trừ (Saga Pattern)](#11-giao-tiếp-liên-dịch-vụ--cơ-chế-bù-trừ-saga-pattern)
12. [Bộ câu hỏi vấn đáp dự đoán &amp; Đáp án chi tiết (18 câu)](#12-bộ-câu-hỏi-vấn-đáp-dự-đoán--đáp-án-chi-tiết)

---

## 1. Tổng quan Kiến trúc Microservices & Polyglot

### 1.1. Microservices là gì?

- Là kiến trúc phần mềm chia nhỏ ứng dụng lớn thành **các dịch vụ nhỏ, độc lập**, mỗi dịch vụ chạy trên tiến trình riêng và đảm nhận một nghiệp vụ cụ thể.
- Các dịch vụ liên lạc với nhau qua giao thức chuẩn nhẹ như **HTTP/REST API**.

### 1.2. Hệ thống trong đồ án gồm 4 Microservices + 1 Gateway:

| Thành phần              | Ngôn ngữ / Nền tảng          | Port           | Nhiệm vụ chính                                                                            |
| ------------------------- | -------------------------------- | -------------- | -------------------------------------------------------------------------------------------- |
| **API Gateway**     | Python (`http.server`, `re`) | **8000** | Điểm vào duy nhất (Single Entry), định tuyến RESTful Regex, CORS, phục vụ Static UI |
| **Auth Service**    | PHP (Built-in Server)            | **8001** | Đăng nhập tài khoản, trừ số dư ví, hoàn tiền (refund)                             |
| **Fee Service**     | PHP (Built-in Server)            | **8002** | Tra cứu học phí SV, kiểm tra trạng thái đóng tiền, cập nhật trạng thái          |
| **OTP Service**     | Python (FastAPI, Uvicorn)        | **8003** | Tạo mã OTP 6 số ngẫu nhiên, gửi email qua SMTP Gmail, xác thực OTP                   |
| **Payment Service** | Java (`HttpServer`, JDBC)      | **8004** | Tạo mã giao dịch, điều phối luồng thanh toán, xử lý giao dịch bù trừ            |

### 1.3. Đặc điểm cốt lõi của đồ án:

1. **Polyglot Architecture (Đa ngôn ngữ):** Kết hợp linh hoạt PHP, Python, Java tận dụng thế mạnh từng ngôn ngữ.
2. **Database per Service:** Mỗi service sở hữu một Database PostgreSQL riêng (`db_auth`, `db_fee`, `db_otp`, `db_payment`), tuyệt đối không query chéo DB của nhau.
3. **Compensating Transaction (Giao dịch bù trừ):** Giải quyết bài toán Distributed Transaction (giao dịch phân tán) khi không thể dùng rollback truyền thống giữa các service độc lập.

---

## 2. FastAPI cơ bản - CRUD trong Memory ([books (1).py](<file:///d:/BAI_TAP_TREN_LOP/gk_KTHDV/Gk_KTHDV/books%20(1).py>))

> [!NOTE]
> Đây là bài học nền tảng đầu tiên: Làm quen với REST API bằng FastAPI, thao tác dữ liệu lưu tạm trong RAM (`list`), chưa có database.

### 2.1. Khởi tạo & Phân biệt Class thường vs Pydantic BaseModel

```python
from fastapi import FastAPI, Body
from pydantic import BaseModel

app = FastAPI()

# Data Model nội bộ (Class Python thuần, không validate tự động)
class Book:
    def __init__(self, id, title, author):
        self.id = id
        self.title = title
        self.author = author

# Request Model (Kế thừa BaseModel để parse JSON & validate kiểu dữ liệu)
class BookRequest(BaseModel):
    id: int
    title: str
    author: str
```

### 2.2. Các HTTP Method & Cơ chế nhận dữ liệu:

- **`GET /books`**: Lấy danh sách toàn bộ sách.
- **`GET /books/?author=...`** (Query Parameter): Tìm sách theo tác giả, dùng `casefold()` để so sánh không phân biệt hoa/thường.
- **`GET /books/{id}`** (Path Parameter): Tìm sách theo ID trên đường dẫn URL.
- **`POST /book/create_book`**: Tạo sách mới nhận body qua schema `BookRequest`.
- **`PUT /book/update_book`**: Cập nhật sách nhận raw body qua `Body()`.
- **`DELETE /books/delete_book/{id}`**: Xóa sách khỏi mảng bằng `BOOKS.pop(i)`.

---

## 3. FastAPI nâng cao - Validation & Schema ([books.py](file:///d:/BAI_TAP_TREN_LOP/gk_KTHDV/Gk_KTHDV/books.py))

> [!NOTE]
> Bản nâng cấp thêm ràng buộc dữ liệu đầu vào bằng `Field`, tự động sinh ID và cấu hình OpenAPI schema.

### 3.1. Ràng buộc dữ liệu với `Field`

```python
from typing import Optional
from pydantic import BaseModel, Field

class BookRequest(BaseModel):
    id: Optional[int] = Field(title="id is not needed")
    title: str = Field(min_length=5)                        # Tối thiểu 5 ký tự
    author: str = Field(min_length=5, max_length=100)       # 5 - 100 ký tự
    published_date: int = Field(gt=1999, lt=2031)          # Năm từ 2000 đến 2030

    class Config:
        json_schema_extra = {
            'example': {
                'title': 'A new book',
                'author': 'my author',
            }
        }
```

### 3.2. Tự động sinh ID & Dictionary Unpacking

```python
def find_book_id(book: Book):
    book.id = 1 if len(BOOKS) == 0 else BOOKS[-1].id + 1
    return book

@app.post("/book/create_book")
async def create_book(request_book: BookRequest):
    new_book = Book(**request_book.dict()) # Unpack dict thành tham số truyền vào __init__
    BOOKS.append(find_book_id(new_book))
```

---

## 4. FastAPI + SQLAlchemy + SQLite ([Nhom2_Book](file:///d:/BAI_TAP_TREN_LOP/gk_KTHDV/Gk_KTHDV/Nhom2_Book))

> [!NOTE]
> Chuyển từ lưu dữ liệu tạm trên RAM sang lưu trữ bền vững với Cơ sở dữ liệu SQLite thông qua ORM SQLAlchemy.

### 4.1. Cấu hình Database & ORM Model

```python
# database.py
SQLALCHEMY_DATABASE_URL = 'sqlite:///./book.db'
engin = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={'check_same_thread': False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engin)
Base = declarative_base()

# models.py
class Book(Base):
    __tablename__ = 'book'
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String)
    author = Column(String)
    complete = Column(Boolean, default=False)
```

### 4.2. Dependency Injection (`Depends`)

```python
# main.py
def get_db():
    db = SessionLocal()
    try:
        yield db      # Cung cấp DB session cho endpoint sử dụng
    finally:
        db.close()    # Đảm bảo LUÔN LUÔN đóng session sau khi request xử lý xong

db_dependency = Annotated[Session, Depends(get_db)]
```

- **Ý nghĩa:** Dependency Injection giúp tách biệt việc quản lý vòng đời kết nối database khỏi logic nghiệp vụ, chống rò rỉ kết nối (connection leak).

---

## 5. API Gateway Pattern & RESTful URL Rewriting ([gateway.py](file:///d:/BAI_TAP_TREN_LOP/gk_KTHDV/Gk_KTHDV/gateway.py))

### 5.1. Bảng ánh xạ RESTful Regex (`REST_MAP`)

Gateway đóng vai trò là **Reverse Proxy** chuyển đổi các URL chuẩn RESTful v1 sang các script PHP hoặc endpoint phía sau:

```python
REST_MAP = [
    # Auth
    (r"^/api/v1/auth/login/?$", "http://localhost:8001/login.php"),
    (r"^/api/v1/auth/users/([^/]+)/deduct/?$", r"http://localhost:8001/deduct_balance.php"),
    (r"^/api/v1/auth/users/([^/]+)/refund/?$", r"http://localhost:8001/refund_balance.php"),
    # Fee
    (r"^/api/v1/fees/students/([^/]+)/?$", r"http://localhost:8002/lookup.php?mssv=\1"),
    (r"^/api/v1/fees/([^/]+)/status/?$", r"http://localhost:8002/check_fee_status.php?ma_hp=\1"),
    (r"^/api/v1/fees/([^/]+)/?$", r"http://localhost:8002/updateFee.php?ma_hp=\1"),
    # OTP
    (r"^/api/v1/otp/send/?$", "http://localhost:8003/send-otp"),
    (r"^/api/v1/otp/verify/?$", "http://localhost:8003/verify-otp"),
    # Payment
    (r"^/api/v1/payments/?$", "http://localhost:8004/createPayment"),
    (r"^/api/v1/payments/confirm/?$", "http://localhost:8004/payment"),
]
```

### 5.2. Cơ chế phân giải URL 2 tầng (Two-Tier Resolution)

```python
def _resolve_dest_url(self, path):
    # 1. Khớp theo URL RESTful v1 chuẩn hóa
    for pattern, replacement in REST_MAP:
        if re.match(pattern, path):
            return re.sub(pattern, replacement, path)
    # 2. Fallback cho các URL legacy kiểu cũ (/api/auth, /api/fee, ...)
    for prefix, target_host in ROUTES.items():
        if path.startswith(prefix):
            return target_host + path[len(prefix):]
    return None
```

- **Lợi ích:** Vừa nâng cấp hệ thống lên chuẩn RESTful v1 hiện đại, vừa duy trì tính tương thích ngược (Backward Compatibility) cho các code cũ.

---

## 6. Auth Service: Đăng nhập, Trừ tiền & Hoàn tiền (PHP)

### 6.1. Singleton Pattern cho Database Connection (`db_auth.php`)

```php
class database {
    private static ?PDO $instance = null;
    private function __construct() {} // Chặn việc khởi tạo object trực tiếp bên ngoài

    public static function getConnection(): PDO {
        if (self::$instance === null) {
            self::$instance = new PDO("pgsql:host=localhost;port=5432;dbname=db_auth", "postgres", "5432", [
                PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION
            ]);
        }
        return self::$instance;
    }
}
```

### 6.2. Xác thực mật khẩu với Bcrypt (`login.php`)

```php
$stmt = $pdo->prepare("SELECT id, username, password, ho_ten, so_du_kha_dung FROM TaiKhoan WHERE username = ?");
$stmt->execute([$username]);
$user = $stmt->fetch(PDO::FETCH_ASSOC);

if ($user && password_verify($password, $user['password'])) {
    // Đăng nhập thành công, trả về thông tin user
}
```

- Mật khẩu lưu trong database được băm bằng thuật toán **bcrypt** (ví dụ: `$2y$10$...`), dùng hàm `password_verify()` so sánh an toàn, chống lộ mật khẩu ngay cả khi DB bị đánh cắp.

### 6.3. API Trừ tiền (`deduct_balance.php`) & Hoàn tiền (`refund_balance.php`)

#### A. API Trừ tiền (`deduct_balance.php`)

```php
$db->beginTransaction();
$updateStmt = $db->prepare("UPDATE TaiKhoan SET so_du_kha_dung = so_du_kha_dung - ? WHERE id = ?");
$updateStmt->execute([$amount, $userId]);
$db->commit();
```

#### B. API Hoàn tiền (`refund_balance.php`)

```php
$db = database::getConnection();
try {
    $db->beginTransaction();
    $updateStmt = $db->prepare("UPDATE TaiKhoan SET so_du_kha_dung = so_du_kha_dung + ? WHERE id = ?");
    $updateStmt->execute([$amount, $userId]);
    $db->commit();
    echo json_encode(["status" => "success", "message" => "Cộng tiền thành công"]);
} catch (Exception $e) {
    if ($db->inTransaction()) {
        $db->rollBack();
    }
    http_response_code(500);
    echo json_encode(["status" => "error", "message" => $e->getMessage()]);
}
```

---

### 6.4. 🧠 CHUYÊN ĐỀ LÝ THUYẾT SÂU: TẠI SAO CẦN `refund_balance`? (RẤT QUAN TRỌNG KHI VẤN ĐÁP)

> [!CAUTION]
> Đây là **câu hỏi điểm 9 - 10** trong môn Kiến trúc hướng dịch vụ! Thầy sẽ hỏi xoáy vào logic tại sao lại sinh ra file `refund_balance.php` và cơ chế hoạt động của nó.

#### 1. Bối cảnh bài toán: Thất bại một phần (Partial Failure / Dual Write)

Trong kiến trúc Monolithic (nguyên khối, 1 database), ta chỉ cần 1 khối lệnh SQL:

```sql
BEGIN TRANSACTION;
  UPDATE TaiKhoan SET so_du = so_du - 15000000;
  UPDATE HocPhi SET trang_thai = 'DA_THANH_TOAN';
COMMIT;
-- Nếu bất kỳ câu nào lỗi -> ROLLBACK toàn bộ một cách tuyệt đối (ACID).
```

Nhưng trong **Microservices**, hai thao tác trên nằm ở **2 database vật lý khác nhau**:

- Trừ tiền nằm ở `db_auth` (Port 8001 - PHP).
- Đánh dấu học phí nằm ở `db_fee` (Port 8002 - PHP).
- Điều phối thanh toán nằm ở `Payment Service` (Port 8004 - Java).

#### 2. Kịch bản "Thảm họa" nếu KHÔNG có `refund_balance`:

1. Sinh viên bấm "Xác nhận OTP".
2. Payment Service gọi Auth Service: `deduct_balance.php` -> **ĐÃ TRỪ 15 TRIỆU** trong tài khoản sinh viên thành công.
3. Ngay sau đó, Payment Service gọi Fee Service `updateFee.php`:
   - Sự cố xảy ra: Đứt cáp mạng, Fee Service sập nguồn, database `db_fee` bị khóa hoặc timeout.
   - Kết quả: Fee Service trả về thất bại hoặc không phản hồi.
4. **Hậu quả nếu không có bù trừ:**
   - Tiền của sinh viên đã bị trừ 15 triệu.
   - Nhưng trạng thái học phí vẫn là `CHUA_THANH_TOAN`.
   - Sinh viên vừa mất tiền vừa bị nợ học phí! Lệnh `conn.rollback()` bên Java chỉ rollback được bảng `GiaoDich` ở `db_payment`, **hoàn toàn không thể rollback tiền đã trừ bên PHP `db_auth`**!

#### 3. Bản chất lý thuyết: Compensating Transaction (Giao dịch bù trừ) & Saga Pattern

- Vì **không thể dùng Rollback truyền thống** qua mạng giữa các database độc lập, Microservices bắt buộc phải sử dụng **Saga Pattern**.
- **Compensating Transaction (Giao dịch bù trừ):** Là một hành động nghiệp vụ chạy ngược lại để triệt tiêu hậu quả của hành động trước đó:
  + Hành động xuôi (Action): **Trừ tiền** (`deduct_balance.php`: `- amount`).
  + Hành động bù trừ (Compensation): **Hoàn tiền** (`refund_balance.php`: `+ amount`).
- **Orchestrator:** `payment_process.java` đóng vai trò là nhạc trưởng (Orchestrator). Khi phát hiện bước sau hỏng (`!updateFeeStatus`), nó chủ động gửi lệnh bù trừ `refundBalance(...)` để trả lại tiền cho người dùng.

#### 4. So sánh học thuật: Two-Phase Commit (2PC) vs Saga Pattern (Compensating Transaction)

Nếu thầy hỏi: *"Sao không dùng giao dịch phân tán 2PC (Two-Phase Commit) mà lại dùng bù trừ?"*

| Tiêu chí                         | Two-Phase Commit (2PC)                                                    | Saga Pattern (Giao dịch bù trừ `refund_balance`)                                      |
| ---------------------------------- | ------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------ |
| **Cơ chế**                 | Khóa tài nguyên trên tất cả DB đến khi mọi bên đồng ý commit | Mỗi service commit ngay lập tức trên DB cục bộ; nếu lỗi thì chạy action bù trừ |
| **Tính nhất quán**        | Strong Consistency (Nhất quán tức thì)                                | **Eventual Consistency** (Nhất quán cuối cùng)                                   |
| **Hiệu năng (Throughput)** | Rất chậm, dễ nghẽn mạng do giữ lock lâu                            | **Rất nhanh, chịu tải cao**, không giữ lock chéo giữa các service            |
| **Điểm lỗi đơn (SPOF)** | Dễ sập cả hệ thống nếu Coordinator chết                            | Các service độc lập, service khác chết vẫn không làm treo DB của mình           |
| **Mức độ phù hợp**      | Hệ thống ngân hàng lõi cũ, mạng LAN nội bộ                       | **Chuẩn mực trong Microservices & Cloud hiện đại**                              |

#### 5. Phân tích kỹ thuật bên trong `refund_balance.php`

- **Method Checking:** Hỗ trợ `OPTIONS` cho Preflight request (CORS) và `POST` cho thực thi.
- **Input Validation:** Kiểm tra bắt buộc phải có `user_id` và số tiền `amount > 0`.
- **Local Transaction:** Dùng `beginTransaction()`, `commit()`, `rollBack()` để đảm bảo thao tác cộng tiền trên `db_auth` không bị lỗi tranh chấp (race condition).
- **Mã phản hồi HTTP:** Trả về `200` nếu hoàn tiền thành công, `400` nếu dữ liệu sai, `500` nếu lỗi database.

#### 6. Câu hỏi "bẫy" nâng cao của giáo viên:

- **Hỏi:** *"Nếu chính bước gọi `refund_balance.php` cũng bị rớt mạng nốt thì sao?"*
- **Đáp:**
  + Trong hệ thống thực tế (Production), người ta sẽ kết hợp thêm **Retry Mechanism (Cơ chế thử lại)** có giãn cách thời gian (Exponential Backoff).
  + Đưa message vào hàng đợi tin cậy (Message Queue như RabbitMQ/Kafka) hoặc lưu vào bảng **Outbox Pattern**.
  + Nếu thử lại nhiều lần vẫn thất bại thì ghi log cảnh báo đặc biệt để bộ phận vận hành đối soát thủ công (Reconciliation).
- **Hỏi:** *"Tính Idempotency (Bất biến) của `refund_balance` là gì?"*
- **Đáp:** Là khả năng gọi API hoàn tiền nhiều lần với cùng một mã giao dịch mà tài khoản **chỉ được cộng tiền đúng 1 lần duy nhất**, tránh việc lỗi mạng gửi lại request làm sinh viên được hoàn tiền gấp đôi.

## 7. Fee Service: Tra cứu & Row-Level Locking (PHP)

### 7.1. Tra cứu học phí sinh viên (`lookup.php`)

```php
$sql = "SELECT sv.mssv, sv.ho_ten_sv, hp.ma_hp, hp.so_tien_can_thanh_toan, hp.trang_thai_thanh_toan 
        FROM sinhvien sv 
        LEFT JOIN hocphi hp ON sv.mssv = hp.mssv 
        WHERE sv.mssv = ?";
```

### 7.2. Khóa dòng dữ liệu chống Race Condition (`check_fee_status.php`)

```php
$sql = "SELECT trang_thai_thanh_toan FROM HocPhi WHERE ma_hp = ? FOR UPDATE";
```

- **`FOR UPDATE` (Row-level locking):** Khóa bản ghi học phí trong suốt transaction, ngăn chặn tình trạng 2 giao dịch đồng thời (concurrency) cùng thanh toán cho 1 mã học phí.

---

## 8. OTP Service: Sinh mã, Email SMTP & Xác thực (Python)

### 8.1. Cấu trúc Endpoint & Tối ưu Schema (`otp.py`)

```python
class SendOtpRequest(BaseModel):
    ma_gd: str
    email: str

class VerifyOtpRequest(BaseModel):
    ma_gd: str       # Khóa chính để tìm giao dịch
    otp_input: str   # Mã 6 số người dùng nhập
```

### 8.2. Quy tắc 3 điều kiện xác thực OTP

Mã OTP hợp lệ phải thỏa mãn đồng thời:

1. `otp_input == otp_db['otp_code']` (Khớp đúng 6 ký tự số)
2. `otp_db['da_su_dung'] == False` (Chưa từng được sử dụng trước đó)
3. `otp_db['thoi_gian_het_han'] > datetime.now()` (Trong vòng 5 phút kể từ lúc sinh mã)
   -> Xác thực thành công thì lập tức cập nhật: `UPDATE PaymentOtp SET da_su_dung = TRUE`.

---

## 9. Payment Service & Giao dịch phân tán (Java)

> [!IMPORTANT]
> Đây là trọng tâm kỹ thuật cao nhất của hệ thống: Đóng vai trò **Orchestrator** điều phối luồng thanh toán và thực hiện **Compensating Transaction** khi có lỗi.

### 9.1. Luồng xử lý giao dịch thanh toán (`executePaymentTransaction`)

```java
conn.setAutoCommit(false); // Bắt đầu transaction cục bộ trên db_payment

// Bước 1: Kiểm tra học phí đã thanh toán trước đó chưa
if (isFeePaid(ma_hp)) {
    conn.rollback();
    failedTransaction(maGd);
    return false;
}

// Bước 2: Gọi Auth Service trừ tiền trong tài khoản
if (!deductBalance(user_id, amount)) {
    conn.rollback();
    failedTransaction(maGd);
    return false;
}

// Bước 3: Cập nhật trạng thái học phí sang DA_THANH_TOAN
if (!updateFeeStatus(ma_hp)) {
    // ⚠️ ĐIỂM QUAN TRỌNG: Đã trừ tiền nhưng không cập nhật được học phí!
    // Phải gọi API hoàn tiền ngay lập tức (Giao dịch bù trừ)
    refundBalance(user_id, amount);
    conn.rollback();
    failedTransaction(maGd);
    return false;
}

// Bước 4: Thành công trọn vẹn -> đánh dấu giao dịch SUCCESS và COMMIT
String updateSql = "UPDATE GiaoDich SET trang_thai='SUCCESS' WHERE ma_gd = ?";
...
conn.commit();
```

### 9.2. Hàm hoàn tiền bù trừ (`refundBalance`)

```java
public static void refundBalance(int user_id, long amount) {
    String payload = String.format("{\"user_id\":%d,\"amount\":%d}", user_id, amount);
    HttpRequest request = HttpRequest.newBuilder()
            .uri(URI.create("http://[::1]:8001/refund_balance.php"))
            .header("Content-Type", "application/json")
            .POST(HttpRequest.BodyPublishers.ofString(payload))
            .build();
    try {
        HttpResponse<String> response = HttpClient.newHttpClient().send(request, HttpResponse.BodyHandlers.ofString());
        System.out.println("Refund result: " + response.body());
    } catch (Exception e) {
        System.err.println("Error while refunding balance: " + e.getMessage());
    }
}
```

---

## 10. Database Design & Nguyên tắc Database per Service

### 10.1. Cấu trúc 4 Database PostgreSQL

```
┌────────────────────────────────┐       ┌────────────────────────────────┐
│      db_auth (Port 8001)       │       │       db_fee (Port 8002)       │
├────────────────────────────────┤       ├────────────────────────────────┤
│ TaiKhoan                       │       │ SinhVien                       │
│  - id (PK)                     │       │  - mssv (PK)                   │
│  - username (UQ)               │       │  - ho_ten_sv                   │
│  - password (bcrypt)           │       │                                │
│  - so_du_kha_dung              │       │ HocPhi                         │
│                                │       │  - ma_hp (PK)                  │
│                                │       │  - mssv (FK -> SinhVien)       │
│                                │       │  - so_tien_can_thanh_toan      │
│                                │       │  - trang_thai_thanh_toan       │
└────────────────────────────────┘       └────────────────────────────────┘

┌────────────────────────────────┐       ┌────────────────────────────────┐
│       db_otp (Port 8003)       │       │    db_payment (Port 8004)      │
├────────────────────────────────┤       ├────────────────────────────────┤
│ PaymentOtp                     │       │ GiaoDich                       │
│  - id (PK)                     │       │  - id (PK)                     │
│  - ma_gd                       │       │  - ma_gd (UQ)                  │
│  - email                       │       │  - user_id (Tham chiếu Auth)   │
│  - otp_code (6 digits)         │       │  - ma_hp (Tham chiếu Fee)      │
│  - da_su_dung (Boolean)        │       │  - so_tien (bigint)            │
│  - thoi_gian_het_han           │       │  - trang_thai (PROCESSING,     │
│                                │       │               SUCCESS, FAILED) │
└────────────────────────────────┘       └────────────────────────────────┘
```

> [!WARNING]
> Trong kiến trúc Database per Service, giữa các database **KHÔNG TỒN TẠI Foreign Key vật lý**. Cột `user_id` và `ma_hp` trong bảng `GiaoDich` chỉ là tham chiếu logic. Tính nhất quán của toàn hệ thống được kiểm soát thông qua các lời gọi API và cơ chế bù trừ.

---

## 11. Giao tiếp liên dịch vụ & Cơ chế Bù trừ (Saga Pattern)

### 11.1. Luồng tuần tự chi tiết (Full Sequence)

```
[Browser]           [API Gateway]       [PaymentService]     [OTPService]      [FeeService]     [AuthService]
   │                      │                    │                   │                 │                │
   │── 1. Đăng nhập ─────>│── Forward ─────────┼───────────────────┼─────────────────┼───────────────>│
   │<── Token/User Info ──│<── Trả kết quả ────┼───────────────────┼─────────────────┼────────────────│
   │                      │                    │                   │                 │                │
   │── 2. Tra cứu MSSV ──>│── Forward ─────────┼───────────────────┼────────────────>│                │
   │<── Thông tin học phí ┤<── Trả kết quả ────┼───────────────────┼─────────────────┤                │
   │                      │                    │                   │                 │                │
   │── 3. Tạo thanh toán >│── Forward ────────>│                   │                 │                │
   │                      │                    │ (Tạo GD: GD1)     │                 │                │
   │<── Trả về ma_gd ─────┤<── ma_gd="GD1" ────│                   │                 │                │
   │                      │                    │                   │                 │                │
   │── 4. Yêu cầu gửi OTP>│── Forward ─────────┼──────────────────>│                 │                │
   │                      │                    │                   │ (Gửi Gmail)     │                │
   │<── Gửi OTP OK ───────┤<── success ────────┼───────────────────│                 │                │
   │                      │                    │                   │                 │                │
   │── 5. Xác nhận OTP ──>│── Forward ────────>│                   │                 │                │
   │   {ma_gd, otp}       │                    │── 6. Verify OTP ─>│                 │                │
   │                      │                    │<── OK ────────────│                 │                │
   │                      │                    │                                     │                │
   │                      │                    │── 7. Kiểm tra trạng thái học phí ──>│                │
   │                      │                    │<── Chưa đóng ───────────────────────│                │
   │                      │                    │                                                      │
   │                      │                    │── 8. Trừ tiền ví sinh viên ─────────────────────────>│
   │                      │                    │<── Trừ tiền thành công ──────────────────────────────│
   │                      │                    │                                     │                │
   │                      │                    │── 9. Cập nhật trạng thái học phí ──>│                │
   │                      │                    │    (Gặp sự cố mạng/lỗi DB)          │                │
   │                      │                    │<── Cập nhật THẤT BẠI ───────────────│                │
   │                      │                    │                                                      │
   │                      │                    │── 10. BÙ TRỪ: Gọi hoàn tiền ────────────────────────>│
   │                      │                    │<── Hoàn tiền thành công ─────────────────────────────│
   │                      │                    │                                                      │
   │                      │                    │ (Cập nhật GD: FAILED)                                │
   │<── Giao dịch thất bại│<── Trả lỗi ────────│                                                      │
```

---

## 12. Bộ câu hỏi vấn đáp dự đoán & Đáp án chi tiết

### 📌 Nhóm 1: Kiến trúc Microservices & Thiết kế hệ thống

#### Q1: Microservices là gì? So sánh với Monolithic?

**Trả lời:**

- **Monolithic (Nguyên khối):** Toàn bộ chức năng gom chung một codebase, chạy chung một tiến trình và một database lớn. Dễ deploy ban đầu nhưng khó bảo trì khi lớn, 1 module lỗi có thể sập cả hệ thống.
- **Microservices:** Chia ứng dụng thành nhiều service độc lập, mỗi service quản lý một nghiệp vụ và database riêng, giao tiếp qua HTTP API.
- **Ưu điểm:** Scale độc lập, cô lập lỗi tốt, áp dụng được kiến trúc Polyglot.
- **Nhược điểm:** Phức tạp trong việc điều phối giao dịch phân tán (Distributed Transaction), trễ mạng (Network Latency), cần quản trị hệ thống phức tạp hơn.

#### Q2: Polyglot trong Microservices là gì? Đồ án áp dụng như thế nào?

**Trả lời:**

- Polyglot là khả năng sử dụng nhiều ngôn ngữ lập trình và công nghệ khác nhau trong cùng một hệ thống.
- **Áp dụng trong đồ án:**
  + **PHP (Auth, Fee):** Phù hợp xử lý truy vấn dữ liệu nhanh, mô hình Request-Response nhẹ.
  + **Python (OTP, Gateway):** Tận dụng FastAPI hiệu năng cao, cú pháp ngắn gọn và thư viện `smtplib` gửi email tiện lợi.
  + **Java (Payment):** Khả năng định kiểu tĩnh chặt chẽ (Strong Typing), xử lý giao dịch tài chính an toàn, quản lý kết nối JDBC ổn định.

#### Q3: Tại sao mỗi Service phải dùng Database riêng (Database per Service)?

**Trả lời:**

- Đảm bảo **tính độc lập (Loose Coupling):** Một service thay đổi schema DB không làm gãy service khác.
- **Cô lập sự cố:** Nếu `db_otp` bị quá tải hoặc treo, các dịch vụ `db_auth`, `db_fee` vẫn hoạt động bình thường.
- Ngăn chặn việc service này can thiệp trực tiếp vào dữ liệu nghiệp vụ của service khác mà không thông qua API.

---

### 📌 Nhóm 2: API Gateway & Định tuyến

#### Q4: API Gateway giải quyết vấn đề gì trong project?

**Trả lời:**

- **Single Entry Point:** Client (trình duyệt) chỉ cần tương tác với duy nhất cổng 8000, không cần biết port của 4 service bên dưới.
- **Bảo mật:** Giấu địa chỉ IP/Port nội bộ của các microservice.
- **Tránh lỗi CORS phức tạp:** Phục vụ giao diện HTML tĩnh cùng domain/port với API.
- **RESTful URL Rewriting:** Chuyển đổi URL đẹp chuẩn RESTful v1 sang các script backend legacy.

#### Q5: Cơ chế ánh xạ URL trong file `gateway.py` mới hoạt động ra sao?

**Trả lời:**

- Dùng mảng `REST_MAP` chứa các biểu thức chính quy (Regex) và target URL.
- Hàm `_resolve_dest_url()` dùng `re.match()` để kiểm tra URL đến:
  + Ví dụ request: `GET /api/v1/fees/students/52400001`
  + Khớp regex: `^/api/v1/fees/students/([^/]+)/?$`
  + Thay thế bằng `re.sub()` -> `http://localhost:8002/lookup.php?mssv=52400001`
- Nếu không khớp `REST_MAP`, hệ thống fallback kiểm tra mảng `ROUTES` kiểu cũ để duy trì tương thích ngược.

---

### 📌 Nhóm 3: Giao dịch phân tán & Thanh toán

#### Q6: Tại sao không thể dùng `ROLLBACK` SQL thông thường khi thanh toán liên service?

**Trả lời:**

- Lệnh `ROLLBACK` của SQL chỉ có tác dụng trong **phạm vi 1 kết nối database cục bộ** (Local Transaction).
- Trong hệ thống microservices, tiền bị trừ ở `db_auth` (Port 8001), còn học phí được ghi nhận ở `db_fee` (Port 8002). Đây là 2 database vật lý tách biệt nằm trên 2 server/service khác nhau, nên một câu lệnh `conn.rollback()` bên Java (Port 8004) không thể can thiệp vào dữ liệu đã commit bên PHP (`db_auth`).

#### Q7: Dự án giải quyết bài toán giao dịch phân tán trên như thế nào?

**Trả lời:**

- Dự án áp dụng **Compensating Transaction (Giao dịch bù trừ)** thuộc mô hình **Saga Pattern**:
- Trong hàm `executePaymentTransaction()` của Java:
  1. Trừ tiền tài khoản thành công qua API `deduct_balance.php`.
  2. Tiếp tục gọi API `updateFee.php` để cập nhật trạng thái học phí.
  3. Nếu bước cập nhật học phí thất bại (`!updateFeeStatus`), Java sẽ lập tức thực hiện giao dịch bù trừ bằng cách gọi API `refund_balance.php` để hoàn trả lại số tiền đã trừ vào ví của sinh viên.
  4. Cuối cùng rollback transaction cục bộ và cập nhật giao dịch thành `FAILED`.

#### Q8: Khóa dòng `FOR UPDATE` trong `check_fee_status.php` có tác dụng gì?

**Trả lời:**

- Kích hoạt cơ chế **Pessimistic Locking (Khóa bi quan)** ở cấp độ dòng trong PostgreSQL.
- Khi một tiến trình đang kiểm tra và chuẩn bị thanh toán cho `ma_hp`, dòng học phí đó bị khóa lại. Các transaction khác cố tình đọc hoặc sửa mã học phí này sẽ phải xếp hàng chờ, tránh lỗi **Double Spending** (thanh toán 2 lần cho 1 hóa đơn học phí).

---

### 📌 Nhóm 4: Bảo mật & Xác thực

#### Q9: Tại sao mật khẩu người dùng phải dùng `password_verify` trong PHP?

**Trả lời:**

- Vì mật khẩu không lưu dưới dạng văn bản thô (Plain Text) mà lưu dưới dạng băm **bcrypt**.
- Chuỗi băm bcrypt có chứa Salt ngẫu nhiên và thuật toán co dãn chi phí (Cost factor). Hàm `password_verify($password, $hash)` tự động trích xuất Salt để kiểm tra mật khẩu hợp lệ mà không cần dịch ngược chuỗi băm về ban đầu.

#### Q10: Nêu 3 lớp bảo mật của mã OTP trong `otp.py`?

**Trả lời:**

1. **Kiểm tra khớp mã:** Mã 6 số nhập vào phải trùng với mã sinh ngẫu nhiên.
2. **Kiểm tra một lần (One-Time):** Trường `da_su_dung` phải là `False`. Sau khi verify thành công lập tức đổi thành `True` để chống tấn công Replay Attack.
3. **Thời hạn hiệu lực:** `thoi_gian_het_han` được thiết lập tối đa 5 phút kể từ lúc tạo, sau 5 phút mã tự động vô hiệu hóa.

---

### 📌 Nhóm 5: FastAPI & SQLAlchemy

#### Q11: Phân biệt `Book` (class thường) và `BookRequest(BaseModel)`?

**Trả lời:**

- `Book`: Class Python thuần túy dùng để khởi tạo đối tượng nghiệp vụ trong bộ nhớ.
- `BookRequest`: Kế thừa `pydantic.BaseModel`, có khả năng tự động ép kiểu, kiểm tra tính hợp lệ của dữ liệu đầu vào (Data Validation) và tự động trả về mã lỗi HTTP 422 Unprocessable Entity nếu client gửi sai cấu trúc.

#### Q12: `yield` trong hàm `get_db()` của FastAPI hoạt động thế nào?

**Trả lời:**

- Đây là cú pháp **Generator** trong Python:
  + Đoạn code trước `yield db` chạy trước khi request vào controller để tạo session kết nối DB.
  + Khi controller chạy xong, luồng thực thi quay lại chạy tiếp đoạn code sau `yield` nằm trong khối `finally: db.close()`.
- Đảm bảo session database luôn được giải phóng sau mỗi request, không bao giờ bị nghẽn connection pool.

---

### 📌 Nhóm 6: Design Patterns đã áp dụng trong đồ án

| Design Pattern                            | Áp dụng ở đâu                                | Mục đích                                                                                    |
| ----------------------------------------- | ------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| **Singleton Pattern**               | `db_auth.php`, `db_fee.php`                   | Đảm bảo duy nhất 1 kết nối PDO được tái sử dụng, tiết kiệm tài nguyên server   |
| **API Gateway Pattern**             | `gateway.py`                                    | Tạo điểm truy cập tập trung, che giấu kiến trúc microservices bên trong               |
| **Dependency Injection**            | `main.py` (FastAPI)                             | Tiêm `db_dependency` vào các controller một cách linh hoạt, dễ unit test              |
| **Saga / Compensating Transaction** | `payment_process.java` & `refund_balance.php` | Hoàn trả trạng thái nhất quán dữ liệu khi giao dịch phân tán gặp lỗi giữa chừng |
| **Reverse Proxy**                   | `gateway.py`                                    | Tiếp nhận request từ client và ủy quyền chuyển tiếp đến các service nội bộ        |
