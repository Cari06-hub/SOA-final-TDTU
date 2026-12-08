# Thiết kế hệ thống – iBanking đóng học phí

Tài liệu này giải thích các quyết định thiết kế chính và đối chiếu từng mục với yêu cầu chấm điểm.

## 1. Đối chiếu yêu cầu chấm điểm

| Yêu cầu | Cách đáp ứng | Bằng chứng |
|---|---|---|
| Kiến trúc Microservices (không phải monolith) | 5 service độc lập, 3 ngôn ngữ, cộng một nhà cung cấp email bên thứ ba giả lập, database riêng cho từng service, triển khai bằng Docker Compose | `docker-compose.yml`, `docs/diagrams/out/architecture.png` |
| OTP qua email | OTP 6 số, hết hạn 5 phút, gửi lại sau 60 giây, khoá sau 5 lần sai, lưu dạng HMAC | `services/otp_service/app/otp_logic.py` |
| Xử lý giao dịch và đồng thời | Saga có bù trừ, khoá dòng, cập nhật có điều kiện, idempotency, unique index | `PaymentService.java`, `tests/integration/test_concurrency.py` |
| Sơ đồ kiến trúc microservices | Sơ đồ kiến trúc, ERD, use case, class, sequence, state | `docs/diagrams/` |
| Giao diện đầy đủ | Đăng nhập, thanh toán, OTP, kết quả, lịch sử, quản trị, tài liệu API | `ui/`, `docs/screenshots/` |
| Kiểm thử | 22 JUnit, 28 unit OTP/Notification, 7 unit Mock Email Provider, 34 test tích hợp/đồng thời/E2E thông báo, E2E Playwright, CI | `.github/workflows/ci.yml` |

## 2. Ranh giới service

- **Auth** sở hữu tài khoản và tiền. Chỉ Auth mới được thay đổi `so_du_kha_dung`, và mọi thay đổi đều được ghi vào `bien_dong_so_du`.
- **Fee** sở hữu học phí, quản lý trạng thái `CHUA_THANH_TOAN → DANG_XU_LY → DA_THANH_TOAN`.
- **OTP/Notification** sở hữu mã OTP và nhật ký email. Service này không biết gì về tiền.
- **Payment** không sở hữu tiền hay học phí. Nó lưu giao dịch và điều phối các service khác qua REST nội bộ.
- **Gateway** là điểm vào duy nhất từ bên ngoài, và chặn toàn bộ `/internal/*`.

Các service gọi nhau nội bộ bằng header `X-Internal-Key`. Người dùng được xác thực bằng JWT HS256: Auth phát hành token, các service khác tự kiểm tra chữ ký nên không cần gọi lại Auth. Mỗi request mang `X-Request-ID` qua mọi service để truy vết, và mọi service ghi log dạng JSON.

## 3. Vì sao chọn Saga thay vì 2PC

Mỗi service có database riêng, nên không có giao dịch ACID trải trên nhiều database. 2PC cần một bộ điều phối giao dịch phân tán và giữ khoá trong suốt thời gian người dùng nhập OTP, có thể kéo dài vài phút. Vì vậy hệ thống dùng **Saga điều phối (orchestration)**:

| Bước | Service | Hành động | Bù trừ khi lỗi |
|---|---|---|---|
| 1 | Payment | INSERT giao dịch `PENDING_OTP` | chuyển sang `FAILED`, `EXPIRED` hoặc `CANCELLED` |
| 2 | Fee | `hold` (giữ chỗ khoản học phí, mặc định 6 phút) | `release` |
| 3 | OTP | gửi OTP | thu hồi OTP |
| 4 | Payment | compare-and-set `PENDING_OTP → PROCESSING` | – |
| 5 | OTP | xác thực OTP | – |
| 6 | Auth | `debit` (trừ tiền) | `refund` (hoàn tiền) |
| 7 | Fee | `settle` (gạch nợ) | – (đây là bước chốt) |
| 8 | Payment | `SUCCESS`, rồi gửi email xác nhận bất đồng bộ | – |

Tất cả các bước và các thao tác bù trừ đều **idempotent**: gọi lại với cùng `ma_gd` cho cùng kết quả. Nhờ đó, job đối soát có thể chạy lại an toàn những giao dịch bị kẹt ở `PROCESSING`, chẳng hạn khi service chết giữa chừng. Job này chạy mỗi 15 giây:

- Nếu Fee đã gạch nợ bằng `ma_gd` đó thì giao dịch được đánh dấu `SUCCESS`.
- Nếu chưa, job hoàn tiền, nhả giữ chỗ và chuyển giao dịch sang `FAILED`.

Vòng đời giao dịch: xem `docs/diagrams/out/state-transaction.png`.

## 4. Tranh chấp đồng thời

### Kịch bản 1 – một tài khoản trả nhiều học phí cùng lúc

```sql
BEGIN;
SELECT so_du_kha_dung FROM tai_khoan WHERE id = :id FOR UPDATE;   -- khoá dòng
UPDATE tai_khoan SET so_du_kha_dung = so_du_kha_dung - :x
 WHERE id = :id AND so_du_kha_dung >= :x;                          -- điều kiện
INSERT INTO bien_dong_so_du (ma_gd, loai, ...) VALUES (:ma_gd, 'DEBIT', ...); -- UNIQUE(ma_gd, loai)
COMMIT;
```

Các lệnh trừ tiền trên cùng một tài khoản chạy tuần tự. Lệnh nào không đủ số dư sẽ nhận `INSUFFICIENT_BALANCE` và Saga chạy bù trừ. Ràng buộc `CHECK (so_du_kha_dung >= 0)` là lớp bảo vệ cuối. Test `test_concurrency.py` bắn 6 giao dịch song song từ một tài khoản chỉ đủ tiền cho 3 giao dịch: kết quả đúng 3 giao dịch thành công và số dư cuối bằng 0.

### Kịch bản 2 – nhiều người cùng trả một học phí

```sql
UPDATE hoc_phi SET trang_thai = 'DANG_XU_LY', ma_gd_giu_cho = :ma_gd, giu_cho_den = now() + :ttl
 WHERE ma_hp = :ma_hp
   AND (trang_thai = 'CHUA_THANH_TOAN'
        OR (trang_thai = 'DANG_XU_LY' AND (giu_cho_den < now() OR ma_gd_giu_cho = :ma_gd)));
```

PostgreSQL đánh giá lại điều kiện WHERE trên phiên bản dòng mới nhất sau khi chờ khoá. Vì vậy chỉ một giao dịch giữ được chỗ, các giao dịch còn lại nhận `409 FEE_LOCKED`. Unique index `ux_gd_success_ma_hp` trên `giao_dich(ma_hp) WHERE trang_thai='SUCCESS'` bảo đảm mỗi khoản học phí chỉ có tối đa một giao dịch thành công. Test bắn 8 người cùng trả một học phí: đúng 1 người giữ được chỗ và chỉ 1 người bị trừ tiền.

### Các tình huống khác

| Tình huống | Cơ chế |
|---|---|
| Bấm "Xác nhận" hai lần | `Idempotency-Key` cùng `UNIQUE(nguoi_nop_id, idempotency_key)` |
| Gửi OTP hai lần song song | compare-and-set `PENDING_OTP → PROCESSING`; request thua nhận `409` |
| Gửi lại OTP liên tục | cooldown 60 giây (`429`), OTP cũ bị thu hồi |
| Đoán OTP | tối đa 5 lần sai thì khoá; OTP lưu dạng HMAC kèm pepper |
| Dò mật khẩu | Gateway khoá IP sau 10 lần đăng nhập sai trong một phút |
| Người dùng bỏ ngang | giữ chỗ tự hết hạn; job chuyển giao dịch sang `EXPIRED` và nhả học phí |

## 5. Tích hợp nhà cung cấp email bên thứ ba

OTP/Notification Service không tự nói chuyện với SMTP mà gọi một **nhà cung cấp email** qua REST, giống cách dùng SendGrid hay Mailgun. Khi demo, nhà cung cấp này là `services/email_provider` (Mock Email Provider, cổng 9000).

```
Payment ──REST──► OTP/Notification ──REST + X-API-Key + Idempotency-Key──► Email Provider ──SMTP──► Mailpit/Gmail
                        ▲                                                         │
                        └──────── API Gateway ◄── webhook email.delivered/bounced ┘  (ký HMAC-SHA256)
```

| Vấn đề | Cách xử lý |
|---|---|
| Đổi nhà cung cấp | Model nội bộ `OutgoingEmail` được ánh xạ sang định dạng riêng của nhà cung cấp trong `to_provider_payload`; API của iBanking không đổi |
| Bí mật | API key và secret của webhook đọc từ biến môi trường, không ghi trong mã nguồn |
| Mạng chập chờn | Timeout 5 giây; lỗi mạng hoặc 5xx được thử lại tối đa 3 lần với **cùng** `Idempotency-Key`, nên nhà cung cấp không gửi trùng email |
| Lỗi từ nhà cung cấp | Không kết nối được → `503`; sai API key → `502`; 5xx → `502`; bị giới hạn tần suất → `429` kèm `Retry-After` |
| Gửi OTP thất bại | OTP bị thu hồi, Payment Service chuyển giao dịch sang `FAILED` và nhả giữ chỗ học phí (bù trừ Saga) |
| Gửi email xác nhận thất bại | Không huỷ thanh toán: đây là thao tác phụ, chỉ ghi `EMAIL_CONFIRMATION FAIL` vào dòng thời gian giao dịch (partial failure) |
| Kết quả gửi đến sau | Nhà cung cấp gọi webhook; OTP Service kiểm tra chữ ký HMAC và timestamp (lệch quá 5 phút thì từ chối), lưu `event_id` vào `su_kien_webhook` để mỗi sự kiện chỉ áp dụng một lần |

Trạng thái trong `nhat_ky_email`: `PENDING → QUEUED → DELIVERED | BOUNCED | FAILED` (kênh PROVIDER) hoặc `PENDING → SENT | FAILED` (kênh SMTP).

## 6. API công khai (qua Gateway, cổng 8000)

| Method | Đường dẫn | Mô tả |
|---|---|---|
| POST | `/api/v1/auth/login` | Đăng nhập, trả về JWT |
| GET | `/api/v1/users/me` | Thông tin người nộp tiền và số dư |
| GET | `/api/v1/users/me/balance-history` | Biến động số dư |
| GET | `/api/v1/students/{mssv}` | Tra cứu sinh viên và học phí cần nộp |
| POST | `/api/v1/payments` | Tạo giao dịch và gửi OTP (header `Idempotency-Key`) |
| GET | `/api/v1/payments` | Lịch sử giao dịch của tôi (admin: tất cả) |
| GET | `/api/v1/payments/{ma_gd}` | Chi tiết giao dịch và các bước Saga |
| POST | `/api/v1/payments/{ma_gd}/confirm` | Xác nhận OTP và thực thi thanh toán |
| POST | `/api/v1/payments/{ma_gd}/otp/resend` | Gửi lại OTP |
| POST | `/api/v1/payments/{ma_gd}/cancel` | Huỷ giao dịch |
| GET | `/api/v1/notifications/me` | Email hệ thống đã gửi cho tôi (JWT) |
| GET | `/api/v1/notifications`, `/api/v1/notifications/stats` | Nhật ký và thống kê email (chỉ ADMIN, sai vai trò trả `403`) |
| POST | `/webhooks/email-provider` | Nhà cung cấp email báo kết quả gửi (chữ ký HMAC) |
| GET/POST/PATCH/DELETE | `/api/v1/users…`, `/api/v1/students…`, `/api/v1/fees…` | Quản trị (vai trò ADMIN) |
| GET | `/health` | Tình trạng các service |

API nội bộ (`/internal/...`) được mô tả trong `ui/openapi.yaml`; Gateway không cho truy cập các API này.

Lỗi trả về cùng một dạng: `{"status": "error", "error": {"code": "FEE_LOCKED", "message": "..."}, "request_id": "..."}`.

## 7. Kịch bản demo gợi ý (khoảng 5 phút)

1. `docker compose up --build`, mở `http://localhost:8000/health` để thấy cả 5 service đều UP.
2. Đăng nhập `tuananh / 123456`, nhập MSSV `52400001`, đồng ý điều khoản, rồi xác nhận.
3. Mở Mailpit ở `http://localhost:8025`, lấy OTP, nhập vào và xem biên lai "ĐÃ THANH TOÁN" cùng dòng thời gian Saga.
4. Thử nhập OTP sai, đợi OTP hết hạn, hoặc dùng tài khoản `chithanh` (không đủ tiền) để thấy các thông báo lỗi.
5. Chạy `python3 scripts/demo_concurrency.py` để xem hai kịch bản tranh chấp.
6. Đăng nhập `admin / admin123` và mở trang quản trị để xem toàn bộ giao dịch, rồi mở tab **Nhật ký email** để thấy email chuyển từ "Nhà cung cấp đã nhận" sang "Đã giao" nhờ webhook.
7. Tạo một tài khoản có email `...@bounce.test` (email bị trả về) hoặc `...@fail.test` (nhà cung cấp lỗi 500) để demo lỗi một phần.
