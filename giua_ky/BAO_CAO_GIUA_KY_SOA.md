# BÁO CÁO DỰ ÁN GIỮA KỲ: PHÂN HỆ ĐÓNG HỌC PHÍ CỦA ỨNG DỤNG iBanking
**Môn học:** CS504070 - Kiến Trúc Hướng Dịch Vụ (SOA)  
**Học kỳ:** Fall, 2026 (HK1/2026-2027)  
**Trường:** Đại học Tôn Đức Thắng - Khoa Công nghệ Thông tin  

---

## MỤC LỤC
1. [Tổng hợp các điểm chỉnh sửa & cải tiến so với ban đầu](#1-tong-hop-cai-tien)
2. [Phân tích nghiệp vụ & Mô hình hóa UML](#2-phan-tich-uml)
   - 2.1. Use Case Diagram
   - 2.2. Đặc tả các Use Case chính
   - 2.3. Lược đồ thực thể mối quan hệ (ERD)
3. [Thiết kế Kiến trúc Microservices](#3-kien-truc-microservices)
   - 3.1. Microservices Architecture Diagram
   - 3.2. Phân rã dịch vụ và trách nhiệm từng service
   - 3.3. Cơ chế giao tiếp liên dịch vụ (Inter-service Communication)
4. [Đặc tả thiết kế RESTful API](#4-dac-ta-api)
   - 4.1. Nguyên tắc thiết kế & Chuẩn hóa URL v1
   - 4.2. Danh mục API chi tiết (Endpoint, Method, Status Code)
5. [Thiết kế Cơ sở dữ liệu (Database per Service)](#5-thiet-ke-db)
6. [Hiện thực Luồng thanh toán & Payment Workflow](#6-payment-workflow)
   - 6.1. Sequence Diagram toàn bộ luồng nghiệp vụ
   - 6.2. Quy trình OTP bảo mật & Mail xác nhận
7. [Hiện thực Transaction & Concurrency (Xử lý đồng thời)](#7-transaction-concurrency)
   - 7.1. Bài toán 1: Nhiều giao dịch đồng thời trên cùng tài khoản
   - 7.2. Bài toán 2: Nhiều tài khoản cùng thanh toán một khoản học phí
   - 7.3. Phân tán Transaction: Mô hình Saga (Compensating Transaction)
8. [Giao diện Người dùng & Tích hợp](#8-ui-integration)
9. [Hướng dẫn Cài đặt & Khởi chạy](#9-huong-dan-chay)

---

<a name="1-tong-hop-cai-tien"></a>
## 1. Tổng hợp các điểm chỉnh sửa & cải tiến so với ban đầu

Trong quá trình đối soát giữa **Đề bài yêu cầu (docs/DE_BAI.md)** và **Source code ban đầu**, hệ thống đã được phát hiện một số hạn chế và được nâng cấp, tối ưu lại:

| STT | Vấn đề trong bản ban đầu | Yêu cầu chuẩn của đề bài | Giải pháp cải tiến đã hiện thực | File can thiệp |
|:---:|:---|:---|:---|:---|
| **1** | **Chưa gửi Email xác nhận sau khi thanh toán thành công** | Đề bài mục 4: *"Gửi email xác nhận giao dịch thành công đến người nộp tiền"* | Bổ sung hàm `sendConfirmationEmail()` trong Payment Service tự động trích xuất email từ JWT token và kích hoạt API `/send-confirmation` của OTP Service để gửi biên lai giao dịch thành công qua SMTP Gmail. | `payment_process.java`, `otp.py` |
| **2** | **Lỗ hổng Concurrency ở `updateFee` (Double Payment)** | Đề bài mục 5: *"Đảm bảo khoản học phí chỉ được thanh toán thành công một lần"* | Thay đổi cơ chế từ update tự do sang **Row-Level Locking (`SELECT ... FOR UPDATE`)** kết hợp **Conditional Update**: `WHERE ma_hp = ? AND trang_thai_thanh_toan = 'CHUA_THANH_TOAN'`. Nếu `rowCount == 0` thì rollback và trả HTTP 409 Conflict. | `updateFee.php`, `payment_process.java` |
| **3** | **Lỗ hổng Race Condition ở `generateMaGd`** | Mã GD sinh bằng `SELECT MAX(ma_gd)` dễ bị trùng lặp khi 2 request đến cùng thời điểm | Thay thế hoàn toàn bằng **PostgreSQL Native Sequence (`SELECT nextval('giaodich_id_seq')`)** đảm bảo Atomic, Unique tuyệt đối trong môi trường đa luồng. | `payment_process.java` |
| **4** | **OTP có thể bị trùng lặp với giao dịch đang active** | Đề bài mục 3: *"Không trùng với OTP đang có hiệu lực của giao dịch khác"* | Xây dựng thuật toán `generate_unique_otp()` truy vấn DB kiểm tra mã vừa sinh có đang active (`da_su_dung = FALSE AND thoi_gian_het_han > NOW()`) ở giao dịch khác hay không trước khi cấp phát. | `otp.py` |
| **5** | **Thiếu chức năng tra cứu Lịch sử giao dịch** | Đề bài mục 1: Quản lý *"Lịch sử các giao dịch đã thực hiện"* | Bổ sung API `GET /api/v1/payments/history?user_id=...` và xây dựng trang giao diện `history.html` hiển thị bảng mã GD, mã HP, số tiền, trạng thái (badge) và ngày giờ. | `payment_process.java`, `gateway.py`, `history.html` |
| **6** | **Số dư khả dụng chưa đồng bộ thời gian thực** | Số dư chỉ lưu trong localStorage lúc đăng nhập, nếu tài khoản bị trừ tiền thì UI không tự cập nhật | Bổ sung API `GET /api/v1/auth/users/me` (`getBalance.php`) và hook `loadRealtimeBalance()` tại giao diện thanh toán để truy vấn số dư thực tế từ database trước khi nộp. | `getBalance.php`, `fee_payment.html` |
| **7** | **Locking số dư ví ở `deduct_balance.php`** | Update trừ tiền chưa khóa bản ghi tài khoản | Bổ sung `SELECT so_du_kha_dung FROM TaiKhoan WHERE id = ? FOR UPDATE` để ngăn chặn race condition chi tiêu vượt số dư. | `deduct_balance.php` |

---

<a name="2-phan-tich-uml"></a>
## 2. Phân tích nghiệp vụ & Mô hình hóa UML

### 2.1. Use Case Diagram

```mermaid
flowchart LR
    User["Người dùng (Khách hàng)"]
    Admin["Quản trị viên (Admin)"]

    subgraph System ["Phân hệ Đóng học phí iBanking"]
        UC1(["Đăng nhập hệ thống"])
        UC2(["Xem thông tin cá nhân & Số dư realtime"])
        UC3(["Tra cứu học phí theo MSSV"])
        UC4(["Khởi tạo giao dịch đóng học phí"])
        UC5(["Xác thực mã OTP qua Email"])
        UC6(["Thanh toán & Nhận thông báo email"])
        UC7(["Xem lịch sử giao dịch"])
        UC8(["Quản trị tài khoản & Dữ liệu học phí"])
    end

    User --> UC1
    User --> UC2
    User --> UC3
    User --> UC4
    User --> UC5
    User --> UC6
    User --> UC7

    Admin --> UC1
    Admin --> UC8

    UC4 -.->|"<<include>>"| UC3
    UC6 -.->|"<<include>>"| UC5
```

### 2.2. Đặc tả Use Case trọng tâm: Thanh toán học phí
- **Actor:** Người dùng đã đăng nhập hệ thống.
- **Tiền điều kiện:** Người dùng có tài khoản hợp lệ, có số dư khả dụng >= số tiền học phí cần nộp. Khoản học phí của sinh viên đang ở trạng thái `CHUA_THANH_TOAN`.
- **Hậu điều kiện:** Số dư tài khoản người dùng bị trừ, trạng thái học phí chuyển thành `DA_THANH_TOAN`, bản ghi giao dịch chuyển sang `SUCCESS`, email xác nhận gửi đến hộp thư người dùng.

### 2.3. Lược đồ quan hệ thực thể (Entity Relationship Diagram - ERD)

Do hệ thống tuân thủ nguyên tắc **Database per Service**, mỗi service quản lý cơ sở dữ liệu độc lập:

```mermaid
erDiagram
    %% db_auth
    TAI_KHOAN {
        int id PK
        varchar username UK
        varchar password
        varchar ho_ten
        varchar sdt
        varchar email UK
        numeric so_du_kha_dung
        varchar role
    }

    %% db_fee
    SINH_VIEN {
        varchar mssv PK
        varchar ho_ten_sv
    }
    HOC_PHI {
        varchar ma_hp PK
        varchar mssv FK
        numeric so_tien_can_thanh_toan
        varchar trang_thai_thanh_toan
    }
    SINH_VIEN ||--o{ HOC_PHI : "co"

    %% db_otp
    PAYMENT_OTP {
        int id PK
        varchar ma_gd
        varchar email
        varchar otp_code
        timestamp thoi_gian_het_han
        boolean da_su_dung
    }

    %% db_payment
    GIAO_DICH {
        int id PK
        varchar ma_gd UK
        int user_id
        varchar ma_hp
        bigint so_tien
        varchar trang_thai
        timestamp thoi_gian_tao
    }
```

---

<a name="3-kien-truc-microservices"></a>
## 3. Thiết kế Kiến trúc Microservices

### 3.1. Microservices Architecture Diagram

```mermaid
flowchart TD
    Client["Trình duyệt Web (SPA Client)"]
    Gateway["API Gateway (Python - Port 8000)\nReverse Proxy, URL Rewriting, CORS, Auth Validation"]

    AuthService["Auth Service (PHP - Port 8001)\nQuản lý tài khoản, Đăng nhập, Số dư ví"]
    FeeService["Fee Service (PHP - Port 8002)\nTra cứu sinh viên, Quản lý trạng thái học phí"]
    OtpService["OTP Service (FastAPI - Port 8003)\nSinh OTP độc nhất, Gửi Mail qua SMTP"]
    PaymentService["Payment Service (Java - Port 8004)\nĐiều phối giao dịch, SAGA, Giao dịch bù trừ"]

    DB_Auth[("PostgreSQL\ndb_auth")]
    DB_Fee[("PostgreSQL\ndb_fee")]
    DB_OTP[("PostgreSQL\ndb_otp")]
    DB_Payment[("PostgreSQL\ndb_payment")]
    GmailSMTP["Gmail SMTP Server\nsmtp.gmail.com:587"]

    Client -->|HTTP / JSON| Gateway
    Gateway -->|/api/v1/auth/*| AuthService
    Gateway -->|/api/v1/fees/*| FeeService
    Gateway -->|/api/v1/otp/*| OtpService
    Gateway -->|/api/v1/payments/*| PaymentService

    AuthService --- DB_Auth
    FeeService --- DB_Fee
    OtpService --- DB_OTP
    PaymentService --- DB_Payment

    PaymentService -->|1. Check Status & Update Fee| FeeService
    PaymentService -->|2. Deduct & Refund Balance| AuthService
    PaymentService -->|3. Verify OTP & Send Mail| OtpService
    OtpService --> GmailSMTP
```

### 3.2. Bảng phân rã dịch vụ và trách nhiệm

| Microservice | Ngôn ngữ & Công nghệ | Port | Database | Trách nhiệm chính |
|---|---|:---:|---|---|
| **API Gateway** | Python (`http.server`, `urllib`, `re`) | **8000** | Không có (Stateless) | Điểm truy cập duy nhất (Single Point of Entry), định tuyến RESTful chuẩn hóa `/api/v1/*`, kiểm soát CORS, phân phối tĩnh cho Frontend UI. |
| **Auth Service** | PHP 8, PDO | **8001** | `db_auth` | Xác thực đăng nhập, phát hành JWT token, cung cấp số dư realtime, trừ tiền tài khoản và thực hiện giao dịch bù trừ (refund tiền). |
| **Fee Service** | PHP 8, PDO | **8002** | `db_fee` | Quản lý thông tin sinh viên, công nợ học phí theo học kỳ; khóa dữ liệu và cập nhật trạng thái `DA_THANH_TOAN`. |
| **OTP Service** | Python (FastAPI, Uvicorn, smtplib) | **8003** | `db_otp` | Sinh mã OTP 6 số ngẫu nhiên không trùng lặp, kiểm soát thời hạn hiệu lực 5 phút, gửi email OTP và email biên lai qua Gmail SMTP. |
| **Payment Service** | Java (`com.sun.net.httpserver`, JDBC) | **8004** | `db_payment` | Nhận yêu cầu nộp học phí, quản lý vòng đời trạng thái giao dịch (`PROCESSING` -> `SUCCESS`/`FAILED`), điều phối distributed transaction (Saga Orchestration). |

---

<a name="4-dac-ta-api"></a>
## 4. Đặc tả thiết kế RESTful API

Hệ thống tuân thủ thiết kế chuẩn RESTful với phiên bản `/api/v1/`, sử dụng đúng HTTP Verbs và mã trạng thái HTTP chuẩn:

| Phân hệ | Endpoint Gateway | Method | Mục đích | Input / Params | Output chính | Status Codes |
|---|---|:---:|---|---|---|:---:|
| **Auth** | `/api/v1/auth/login` | `POST` | Đăng nhập tài khoản | `username`, `password` | `access_token` (JWT), thông tin user | `200`, `400`, `401` |
| **Auth** | `/api/v1/auth/users/me` | `GET` | Lấy số dư realtime | Header: `Bearer <token>` | `so_du_kha_dung`, họ tên, email | `200`, `401`, `404` |
| **Auth** | `/api/v1/auth/users/{id}/deduct` | `POST` | Trừ số dư khả dụng | `user_id`, `amount` | `{"status":"success"}` | `200`, `400`, `404` |
| **Auth** | `/api/v1/auth/users/{id}/refund` | `POST` | Hoàn tiền (Compensating) | `user_id`, `amount` | `{"status":"success"}` | `200`, `400` |
| **Fee** | `/api/v1/fees/students/{mssv}` | `GET` | Tra cứu học phí SV | Path: `mssv` | `ho_ten_sv`, `ma_hp`, `so_tien`, `trang_thai` | `200`, `404` |
| **Fee** | `/api/v1/fees/{ma_hp}/status` | `GET` | Kiểm tra học phí đã đóng chưa | Path: `ma_hp` | `{"isPaid": true/false}` | `200`, `404` |
| **Fee** | `/api/v1/fees/{ma_hp}` | `PATCH` / `GET` | Cập nhật gạch nợ học phí | Path: `ma_hp` | `{"status":"success"}` | `200`, `409`, `500` |
| **OTP** | `/api/v1/otp/send` | `POST` | Tạo và gửi mã OTP qua email | `ma_gd`, `email` | `{"status":"success"}` | `200`, `400`, `401` |
| **OTP** | `/api/v1/otp/verify` | `POST` | Xác thực mã OTP | `ma_gd`, `otp_input` | `{"status":"success"/"fail"}` | `200`, `400`, `401` |
| **OTP** | `/api/v1/otp/confirm-email` | `POST` | Gửi email thông báo nộp tiền OK | `email`, `ma_gd`, `so_tien`, `ma_hp` | `{"status":"success"}` | `200`, `400` |
| **Payment**| `/api/v1/payments` | `POST` | Khởi tạo giao dịch đóng học phí | `userId`, `amount`, `ma_hp` | `{"status":"success", "maGd":"GD..."}` | `200`, `400`, `401` |
| **Payment**| `/api/v1/payments/confirm` | `POST` | Xác thực OTP & trừ tiền toàn bộ | `ma_gd`, `otp_input` | `{"status":"success", "ma_gd":"..."}` | `200`, `400`, `401` |
| **Payment**| `/api/v1/payments/history` | `GET` | Lịch sử giao dịch cá nhân | Query: `user_id` | Danh sách các record `GiaoDich` | `200`, `400`, `401` |

---

<a name="5-thiet-ke-db"></a>
## 5. Thiết kế Cơ sở dữ liệu (Database per Service)

Hệ thống triển khai 4 cơ sở dữ liệu quan hệ trên hệ quản trị **PostgreSQL**:

1. **`db_auth`**:
   - Bảng `TaiKhoan`: `id` (PK), `username` (Unique), `password` (BCrypt hash), `ho_ten`, `sdt`, `email` (Unique), `so_du_kha_dung` (Numeric), `role` (`user`/`admin`).
2. **`db_fee`**:
   - Bảng `SinhVien`: `mssv` (PK), `ho_ten_sv`.
   - Bảng `HocPhi`: `ma_hp` (PK), `mssv` (FK), `so_tien_can_thanh_toan` (Numeric), `trang_thai_thanh_toan` (`CHUA_THANH_TOAN` / `DA_THANH_TOAN`).
3. **`db_otp`**:
   - Bảng `PaymentOtp`: `id` (PK, Serial), `ma_gd` (Varchar), `email` (Varchar), `otp_code` (Char 6), `thoi_gian_het_han` (Timestamp), `da_su_dung` (Boolean).
4. **`db_payment`**:
   - Bảng `GiaoDich`: `id` (PK), `ma_gd` (Unique, sinh tự động từ sequence `giaodich_id_seq`), `user_id` (Int), `ma_hp` (Varchar), `so_tien` (Bigint), `trang_thai` (`PROCESSING` / `SUCCESS` / `FAILED`), `thoi_gian_tao` (Timestamp).

---

<a name="6-payment-workflow"></a>
## 6. Hiện thực Luồng thanh toán & Payment Workflow

### 6.1. Sequence Diagram toàn diện luồng thanh toán

```mermaid
sequenceDiagram
    autonumber
    actor User as Người dùng
    participant UI as Web Frontend
    participant GW as API Gateway (8000)
    participant Pay as Payment Service (8004)
    participant Auth as Auth Service (8001)
    participant Fee as Fee Service (8002)
    participant OTP as OTP Service (8003)
    participant Mail as Gmail SMTP Server

    User->>UI: Nhập MSSV & Nhấn Tra cứu
    UI->>GW: GET /api/v1/fees/students/{mssv}
    GW->>Fee: Query SinhVien JOIN HocPhi
    Fee-->>UI: Thông tin sinh viên & Học phí cần nộp

    User->>UI: Chọn Đồng ý điều khoản & Xác nhận giao dịch
    UI->>GW: POST /api/v1/payments (userId, amount, ma_hp)
    GW->>Pay: createPayment()
    Pay->>Fee: Check học phí đã đóng chưa?
    Pay->>Pay: Kiểm tra có GD nào đang PROCESSING không?
    Pay-->>UI: Trả về ma_gd (VD: GD4)

    UI->>GW: POST /api/v1/otp/send (ma_gd, email)
    GW->>OTP: Tạo OTP không trùng & Hạn 5 phút
    OTP->>Mail: Gửi mã OTP 6 số qua email
    Mail-->>User: Nhận email chứa OTP

    User->>UI: Nhập mã OTP & Nhấn Xác nhận
    UI->>GW: POST /api/v1/payments/confirm (ma_gd, otp)
    GW->>Pay: executePaymentTransaction()
    Pay->>OTP: Verify OTP (Chưa dùng, còn hạn)
    OTP-->>Pay: Hợp lệ (Đánh dấu da_su_dung = true)

    Note over Pay,Auth: Bước 1: Trừ tiền tài khoản
    Pay->>Auth: POST /deduct_balance.php
    Auth-->>Pay: Trừ tiền thành công

    Note over Pay,Fee: Bước 2: Gạch nợ học phí (Conditional Lock)
    Pay->>Fee: GET /updateFee.php
    alt Cập nhật học phí thành công
        Fee-->>Pay: Success
        Pay->>Pay: Cập nhật GiaoDich -> SUCCESS
        Pay->>OTP: Gửi Email xác nhận thành công
        OTP->>Mail: Gửi biên lai đến email
        Pay-->>UI: Thanh toán thành công (200 OK)
        UI-->>User: Chuyển hướng & Báo thành công
    else Gạch nợ thất bại (Bị tranh chấp / Lỗi mạng)
        Fee-->>Pay: 409 Conflict / Error
        Note over Pay,Auth: Kích hoạt Giao dịch bù trừ (Saga Compensation)
        Pay->>Auth: POST /refund_balance.php (Hoàn tiền)
        Pay->>Pay: Cập nhật GiaoDich -> FAILED
        Pay-->>UI: Báo lỗi giao dịch thất bại
    end
```

---

<a name="7-transaction-concurrency"></a>
## 7. Hiện thực Transaction & Concurrency (Xử lý đồng thời)

Đề bài yêu cầu nghiêm ngặt tính toàn vẹn dữ liệu trong 2 kịch bản đồng thời. Hệ thống đã hiện thực giải pháp như sau:

### 7.1. Bài toán 1: Nhiều giao dịch đồng thời trên cùng một tài khoản
- **Nguy cơ:** 2 giao dịch diễn ra song song cùng đọc số dư cũ, dẫn đến chi tiêu vượt quá số dư khả dụng (Double Spending).
- **Giải pháp hiện thực:**
  1. Trong `deduct_balance.php`, sử dụng **Row-Level Locking**:
     ```sql
     SELECT so_du_kha_dung FROM TaiKhoan WHERE id = ? FOR UPDATE;
     ```
     Lệnh này khóa hàng của tài khoản trong cơ sở dữ liệu `db_auth` ngay khi transaction bắt đầu, buộc request thứ hai phải đợi transaction đầu hoàn tất.
  2. Bổ sung điều kiện nguyên tử (Atomic Conditional Update):
     ```sql
     UPDATE TaiKhoan
     SET so_du_kha_dung = so_du_kha_dung - ?
     WHERE id = ? AND so_du_kha_dung >= ?;
     ```
  3. Kiểm tra `rowCount() === 0` -> Rollback ngay lập tức và trả mã lỗi `400 Bad Request` nếu số dư không còn đủ.

### 7.2. Bài toán 2: Nhiều tài khoản cùng thanh toán một khoản học phí
- **Nguy cơ:** 2 người cùng đóng học phí cho 1 sinh viên tại cùng 1 giây, cả 2 đều bị trừ tiền nhưng học phí chỉ cần nộp 1 lần.
- **Giải pháp hiện thực 3 lớp phòng vệ:**
  1. **Lớp 1 (Lúc khởi tạo giao dịch):** Hàm `isPaymentProcessing()` kiểm tra trong `GiaoDich` nếu đang có mã GD khác cho cùng `ma_hp` ở trạng thái `PROCESSING` thì chặn ngay từ đầu.
  2. **Lớp 2 (Trước khi trừ tiền):** Gọi `isFeePaid(ma_hp)` sang Fee Service để kiểm tra trạng thái mới nhất.
  3. **Lớp 3 (Lúc gạch nợ học phí - Concurrency Lock):** Trong `updateFee.php`:
     ```sql
     SELECT trang_thai_thanh_toan FROM HocPhi WHERE ma_hp = ? FOR UPDATE;
     UPDATE HocPhi SET trang_thai_thanh_toan = 'DA_THANH_TOAN'
     WHERE ma_hp = ? AND trang_thai_thanh_toan = 'CHUA_THANH_TOAN';
     ```
     Nếu giao dịch nào vào sau, row lock sẽ giữ lại cho đến khi transaction trước commit. Khi đọc được trạng thái đã là `DA_THANH_TOAN`, lệnh update trả về 0 dòng -> trả về HTTP `409 Conflict`.

### 7.3. Giao dịch phân tán & Cơ chế bù trừ (Saga Pattern)
Vì các service lưu trữ trên 4 database độc lập, không thể sử dụng một lệnh `ROLLBACK` SQL xuyên suốt giữa các microservices. Hệ thống áp dụng **Saga Pattern (Orchestration by Payment Service)**:
- Nếu bước trừ tiền ở Auth Service thành công, nhưng bước gạch nợ ở Fee Service bị lỗi hoặc xung đột (`409 Conflict` do người khác đã đóng trước):
  -> Payment Service tự động kích hoạt **Compensating Transaction** gọi sang `refund_balance.php` của Auth Service để hoàn trả 100% số tiền đã trừ vào ví của người dùng, đưa hệ thống về trạng thái nhất quán.

---

<a name="8-ui-integration"></a>
## 8. Giao diện Người dùng & Tích hợp

Giao diện Single Page / Multi-page Web thân thiện, responsive, hỗ trợ trọn vẹn luồng trải nghiệm:
1. **Trang Đăng nhập (`login.html`):** Xác thực tài khoản, lưu trữ JWT token và user profile trong `localStorage`.
2. **Trang Tra cứu & Thanh toán (`fee_payment.html`):**
   - Tự động điền thông tin người nộp (Họ tên, SĐT, Email) ở chế độ readonly.
   - Hiển thị **số dư thời gian thực** (Realtime Balance) thông qua API `/api/v1/auth/users/me`.
   - Tra cứu nhanh thông tin sinh viên và số tiền học phí bằng AJAX.
   - Kiểm tra điều kiện: Số dư khả dụng >= Tiền học phí và checkbox điều khoản mới kích hoạt nút nộp tiền.
3. **Trang Nhập mã OTP (`otp_verify.html`):**
   - Đếm ngược hiệu lực 60 giây và cho phép gửi lại mã OTP.
   - Tự động liên kết mã giao dịch và xác thực qua backend.
4. **Trang Lịch sử giao dịch (`history.html`):**
   - Hiển thị bảng chi tiết các giao dịch đã thực hiện: Mã GD, Mã học phí, Số tiền, Ngày giờ và Trạng thái dạng Badge màu (`SUCCESS` xanh, `FAILED` đỏ, `PROCESSING` vàng).
5. **Thanh điều hướng (`header.html`):**
   - Tích hợp menu chuyển đổi nhanh giữa Thanh toán, Xem lịch sử và nút **Đăng xuất** an toàn.

---

<a name="9-huong-dan-chay"></a>
## 9. Hướng dẫn Cài đặt & Khởi chạy

### 9.1. Khởi chạy toàn bộ hệ thống bằng 1 click
Hệ thống đã có sẵn script batch tự động khởi chạy cả 4 service và API Gateway:
```cmd
cd d:\BAI_TAP_TREN_LOP\gk_KTHDV\Gk_KTHDV
run_all.bat
```

### 9.2. Khởi chạy thủ công từng thành phần

1. **Khởi động API Gateway:**
   ```bash
   python gateway.py
   # Gateway lắng nghe tại http://localhost:8000
   ```
2. **Khởi động Auth Service (Port 8001):**
   ```bash
   cd services/auth_service
   php -S 0.0.0.0:8001
   ```
3. **Khởi động Fee Service (Port 8002):**
   ```bash
   cd services/fee_service
   php -S 0.0.0.0:8002
   ```
4. **Khởi động OTP Service (Port 8003):**
   ```bash
   cd services/otp_service
   python otp.py
   ```
5. **Biên dịch & Khởi động Payment Service (Port 8004):**
   ```bash
   cd services/payment_service
   javac -encoding UTF-8 -cp "postgresql-42.7.3.jar;." payment_process.java db_payment.java
   java -cp "postgresql-42.7.3.jar;." services.payment_service.payment_process
   ```

### 9.3. Truy cập ứng dụng
- **Giao diện người dùng:** [http://localhost:8000](http://localhost:8000) (tự động chuyển hướng đến `/login.html`).
- **Tài khoản kiểm thử:**
  - Username: `sinhvien` | Password: `123` (Số dư mẫu: 20,000,000 đ)
  - Sinh viên kiểm thử học phí: `52400001` hoặc `52400116`
- **Tài liệu API Swagger:** [http://localhost:8000/docs.html](http://localhost:8000/docs.html)
