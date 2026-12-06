# KẾ HOẠCH HOÀN THIỆN ĐỒ ÁN CUỐI KỲ – PHÂN HỆ ĐÓNG HỌC PHÍ iBanking

Mục tiêu: đạt mức **9.0 – 10** theo thang chấm (đủ mức 8 + code chất lượng, ownership rõ, API docs,
automated test, Docker Compose, concurrency test, idempotency, API Gateway, logging/tracing).

---

## 0. Hiện trạng (đã rà soát code trên nhánh `dev`)

| Hạng mục | Đã có | Vấn đề / còn thiếu |
|---|---|---|
| Kiến trúc | 4 service: Auth (PHP:8001), Fee (PHP:8002), OTP (Python FastAPI:8003), Payment (Java:8004) + Gateway (Python:8000), mỗi service 1 DB riêng | Host/port/mật khẩu DB **hardcode `localhost`** → không chạy được trong Docker |
| Concurrency cùng tài khoản | `deduct_balance.php` dùng `SELECT … FOR UPDATE` + `UPDATE … WHERE so_du >= ?` | Đúng hướng. Nhưng endpoint nhận `user_id` từ body → user A trừ được tiền user B (lỗ hổng) |
| Concurrency cùng học phí | `updateFee.php` dùng `FOR UPDATE` + update có điều kiện | `createPayment` kiểm tra `isPaymentProcessing` kiểu *check-then-act* → race; không có ràng buộc DB |
| Payment Service | Saga: trừ tiền → gạch nợ → (lỗi thì) hoàn tiền | **Dùng 1 `static Connection` chung cho mọi thread** + `setAutoCommit(false)` → các request đồng thời giẫm transaction của nhau (bug nghiêm trọng). Không idempotency; hoàn tiền thất bại thì mất tiền |
| API Gateway | Định tuyến REST `/api/v1/...` | `http.server.HTTPServer` **đơn luồng** → mọi request bị xếp hàng, demo concurrency qua gateway là "giả". Còn route cũ `/api/otp/...` |
| OTP | 6 số, hạn 5 phút, dùng 1 lần, gắn `ma_gd`, gửi Gmail | Dùng `random` (không an toàn), không giới hạn số lần nhập sai, **mật khẩu SMTP hardcode trong repo** |
| Database | 4 file dump `import_db/*.sql` | Dump có `LOCALE 'Chinese…_China.936'` (lỗi trên Linux/Docker), bảng `taikhoan` thiếu cột `role` mà `login.php` đang SELECT, chỉ 1 user mẫu, thiếu CHECK constraint |
| UI | login, fee_payment, otp_verify, history, docs (Swagger) | Chưa có trang kết quả giao dịch, history lấy `user_id` từ localStorage thay vì token |
| Tài liệu | Báo cáo giữa kỳ, swagger JSON | README gần như trống; chưa có Use Case / ERD / Architecture Diagram trong repo |
| Deploy / Test | `run_all.bat` (chỉ Windows) | Không Docker, không test; file `.class`, `__pycache__` bị commit |

---

## 1. Kiến trúc mục tiêu

```
                 ┌──────────────── Browser (UI tĩnh) ────────────────┐
                 │ login → tra cứu → xác nhận → OTP → kết quả/lịch sử │
                 └───────────────────────┬────────────────────────────┘
                                         │ HTTP + JWT
                              ┌──────────▼──────────┐
                              │ API Gateway (:8000) │  route, CORS, X-Request-ID, log, rate-limit
                              └──┬──────┬──────┬────┘
            ┌────────────────────┘      │      └─────────────────────┐
   ┌────────▼───────┐   ┌──────────────▼───┐   ┌──────────────────┐  │
   │ Auth Service   │   │ Fee Service      │   │ OTP/Notification │  │
   │ PHP  :8001     │   │ PHP  :8002       │   │ FastAPI :8003    │──┼──► SMTP (Gmail / MailHog)
   │ db_auth        │   │ db_fee           │   │ db_otp           │  │
   └───────▲────────┘   └────────▲─────────┘   └────────▲─────────┘  │
           │ internal (X-Internal-Key)                  │            │
           └──────────────┬──────────┴──────────────────┘   ┌────────▼────────┐
                          └─────────────────────────────────│ Payment Service │
                                (orchestrator – Saga)       │ Java :8004      │
                                                            │ db_payment      │
                                                            └─────────────────┘
```

Giữ nguyên stack đa ngôn ngữ (đây là điểm cộng khi giải thích "polyglot microservices"),
không viết lại – chỉ sửa và bổ sung.

**Data ownership:** mỗi service chỉ đọc/ghi DB của mình; service khác muốn thay đổi dữ liệu phải gọi API.

---

## 2. Thiết kế luồng thanh toán (Saga có reservation – phần ăn điểm Transaction & Concurrency)

1. `POST /api/v1/payments` (UI gửi `ma_hp`, header `Idempotency-Key`)
   - Payment lấy `user_id` **từ JWT**, gọi Fee lấy số tiền thật (không tin số tiền client gửi).
   - Gọi Fee `POST /internal/fees/{ma_hp}/hold` → `UPDATE hocphi SET trang_thai='DANG_XU_LY', hold_by=ma_gd, hold_until=now()+5'
     WHERE ma_hp=? AND (trang_thai='CHUA_THANH_TOAN' OR (trang_thai='DANG_XU_LY' AND hold_until<now()))`.
     rowCount = 0 → **409** "Học phí đang được người khác thanh toán / đã thanh toán". ⇒ **giải quyết tình huống 2 người cùng trả 1 MSSV**.
   - Insert `giaodich` trạng thái `PENDING_OTP`; gọi OTP service sinh & gửi OTP.
2. `POST /api/v1/payments/{ma_gd}/confirm` với `{otp}`
   - Khóa dòng giao dịch: `SELECT … FOR UPDATE`; nếu đã `SUCCESS` → trả lại kết quả cũ (**idempotent**).
   - OTP verify (atomic: `UPDATE paymentotp SET da_su_dung=true WHERE ma_gd=? AND otp=? AND NOT da_su_dung AND het_han>now() RETURNING id`).
   - Auth `POST /internal/accounts/{id}/debit` (kèm `ma_gd` làm idempotency key, có bảng `balance_ledger` UNIQUE(ma_gd, loai))
     → `FOR UPDATE` + `WHERE so_du >= amount` ⇒ **giải quyết tình huống nhiều giao dịch trên cùng tài khoản**.
   - Fee `POST /internal/fees/{ma_hp}/settle` (chỉ khi `hold_by = ma_gd`) → `DA_THANH_TOAN`.
   - Lỗi bước nào → **bù trừ**: `credit` hoàn tiền (idempotent theo `ma_gd`) + `release` học phí; giao dịch `FAILED`.
   - Thành công → `SUCCESS`, gọi OTP/Notification gửi email xác nhận (lỗi email không rollback tiền, chỉ log).
3. Job nền trong Payment: quét giao dịch `PENDING_OTP` quá 5 phút → `EXPIRED` + release hold.

Ràng buộc DB làm "lưới an toàn cuối cùng":
- `taikhoan`: `CHECK (so_du_kha_dung >= 0)`.
- `hocphi`: `CHECK (trang_thai IN ('CHUA_THANH_TOAN','DANG_XU_LY','DA_THANH_TOAN'))`, `CHECK (so_tien > 0)`.
- `giaodich`: `CREATE UNIQUE INDEX ux_gd_success ON giaodich(ma_hp) WHERE trang_thai='SUCCESS'`.
- `paymentotp`: `CREATE UNIQUE INDEX ux_otp_active ON paymentotp(otp_code) WHERE da_su_dung = false` (+ kiểm tra hạn trong code).

---

## 3. Danh sách công việc theo giai đoạn

### Giai đoạn 1 – Sửa lỗi nền tảng (bắt buộc, ưu tiên cao nhất)
- [ ] **Payment (Java):** bỏ `static Connection`, dùng connection mới mỗi request (hoặc HikariCP); mỗi transaction dùng try-with-resources.
- [ ] **Gateway:** đổi sang `ThreadingHTTPServer`; xóa route cũ `/api/otp/...`, UI chỉ dùng `/api/v1/...`.
- [ ] **Bảo mật:** đưa toàn bộ cấu hình (DB host/user/pass, JWT_SECRET, SMTP, URL service) ra **biến môi trường** + `.env.example`.
      ⚠️ Mật khẩu ứng dụng Gmail đang nằm trong `otp.py` → **thu hồi (revoke) app password đó trên Google ngay**, tạo cái mới để trong `.env` (không commit).
- [ ] Endpoint nội bộ (debit/credit/hold/settle/release) chỉ nhận request có header `X-Internal-Key`; gateway **không** expose chúng.
- [ ] Lấy `user_id` từ JWT ở mọi nơi (history, payment) – không nhận từ client.
- [ ] Dọn repo: xóa `*.class`, `__pycache__`, cập nhật `.gitignore`.

### Giai đoạn 2 – Database
- [ ] Viết lại `db/init/01_auth.sql … 04_payment.sql` sạch (không locale Windows, có `role`, CHECK, index, FK `hocphi.mssv → sinhvien`).
- [ ] Bảng mới: `balance_ledger` (Auth), cột `hold_by`, `hold_until` (Fee), `idempotency_key`, `updated_at`, `ly_do_loi` (Payment), `so_lan_sai` (OTP).
- [ ] Dữ liệu mẫu phục vụ demo: ≥3 user (1 user số dư thấp để demo "không đủ tiền"), ≥6 sinh viên/khoản học phí (có cái đã thanh toán, cái chưa).

### Giai đoạn 3 – Hoàn thiện nghiệp vụ & REST API
- [ ] Chuẩn hóa API (bảng bên dưới), response thống nhất `{status, data | error:{code,message}}`, status code đúng (400/401/403/404/409/422/500/502).
- [ ] Validation đầu vào (MSSV đúng định dạng, OTP 6 chữ số, …).
- [ ] OTP: dùng `secrets`, tối đa 5 lần nhập sai, gửi lại OTP vô hiệu OTP cũ, cooldown 60s.
- [ ] Email: template HTML OTP + email biên lai thành công.
- [ ] Hiện thực Saga + idempotency + job hết hạn như mục 2.
- [ ] Logging dạng JSON kèm `X-Request-ID` truyền xuyên suốt các service (tracing đơn giản); endpoint `GET /health` cho mỗi service.

| Method | URI (qua Gateway) | Mô tả | Status chính |
|---|---|---|---|
| POST | `/api/v1/auth/login` | Đăng nhập, trả JWT | 200, 400, 401 |
| GET | `/api/v1/auth/me` | Thông tin + số dư người đang đăng nhập | 200, 401 |
| GET | `/api/v1/fees/students/{mssv}` | Tra cứu SV + học phí còn nợ | 200, 404 |
| POST | `/api/v1/payments` | Khởi tạo giao dịch (+ gửi OTP) | 201, 400, 402, 409 |
| POST | `/api/v1/payments/{ma_gd}/otp/resend` | Gửi lại OTP | 200, 409, 429 |
| POST | `/api/v1/payments/{ma_gd}/confirm` | Xác nhận OTP & thực thi | 200, 400, 409, 410 |
| GET | `/api/v1/payments/{ma_gd}` | Kết quả 1 giao dịch | 200, 404 |
| GET | `/api/v1/payments/history` | Lịch sử của user (từ JWT) | 200, 401 |
| *internal* | `/internal/accounts/{id}/debit|credit`, `/internal/fees/{ma_hp}/hold|settle|release`, `/internal/otp`, `/internal/notifications` | Service-to-service | — |

(Các API CRUD admin hiện có giữ lại như phần mở rộng.)

### Giai đoạn 4 – Giao diện (UI)
Giữ HTML/CSS/JS thuần (đã có, chạy qua gateway), làm lại cho thống nhất và đủ luồng:
- [ ] `login.html` – form, báo lỗi rõ, lưu token; tự chuyển trang nếu đã đăng nhập.
- [ ] `fee_payment.html` – 3 khối: **Người nộp tiền** (readonly, lấy từ `/auth/me`), **Thông tin học phí** (nhập MSSV → tự tra cứu, debounce, hiện tên SV + số tiền / "đã thanh toán"), **Thanh toán** (số dư, số tiền, checkbox điều khoản). Nút *Xác nhận giao dịch* chỉ bật khi hợp lệ và số dư ≥ học phí.
- [ ] `otp_verify.html` – 6 ô nhập OTP, đồng hồ đếm ngược 5:00, nút gửi lại (cooldown), hiển thị số lần sai còn lại.
- [ ] **Mới** `result.html` – màn hình kết quả (thành công/thất bại, mã GD, số tiền, số dư mới).
- [ ] `history.html` – bảng lịch sử, badge trạng thái, lọc theo trạng thái.
- [ ] Header chung: tên user, số dư, menu (Thanh toán / Lịch sử / API Docs / Đăng xuất); toast lỗi; loading state; responsive mobile.
- [ ] Hết hạn JWT (401) → tự về trang đăng nhập.

### Giai đoạn 5 – Docker & Deployment
- [ ] Dockerfile cho từng service (php:8.3-cli + pdo_pgsql; python:3.12-slim; eclipse-temurin:21; gateway).
- [ ] `docker-compose.yml`: 1 container PostgreSQL (4 database, init script) hoặc 4 container DB riêng; **MailHog** (SMTP giả, xem mail tại `:8025`) để demo không cần Gmail; healthcheck + `depends_on`.
- [ ] Chạy cả hệ thống bằng 1 lệnh `docker compose up --build`. Giữ `run_all.bat` cho chạy local.

### Giai đoạn 6 – Testing (điểm 9–10)
- [ ] Unit test: OTP (pytest), logic Payment (JUnit), PHP (PHPUnit hoặc script test API).
- [ ] Integration/E2E test API (pytest + requests) chạy trên docker compose: login → lookup → create → lấy OTP từ MailHog API → confirm → kiểm tra số dư/học phí/lịch sử.
- [ ] **Concurrency test** (script `tests/concurrency_test.py`, dùng thread/asyncio):
  1. 10 request trả 10 khoản học phí khác nhau cùng lúc từ 1 tài khoản chỉ đủ tiền cho 3 → đúng 3 SUCCESS, số dư ≥ 0, tổng trừ = tổng học phí đã gạch.
  2. 5 tài khoản cùng trả 1 MSSV → đúng 1 SUCCESS, 4 bị 409, chỉ 1 tài khoản bị trừ tiền.
  3. Gửi confirm 2 lần cùng `ma_gd` → chỉ trừ tiền 1 lần (idempotency).
- [ ] (Tùy chọn) Playwright E2E cho UI; GitHub Actions chạy test.

### Giai đoạn 7 – Tài liệu & Demo
- [ ] `README.md`: giới thiệu, kiến trúc, yêu cầu, cấu hình `.env`, chạy bằng Docker & chạy thủ công, tài khoản demo, cách chạy test.
- [ ] `docs/`: **Use Case Diagram**, **ERD** (4 DB), **Microservices Architecture Diagram**, **Sequence Diagram** luồng thanh toán & Saga bù trừ (vẽ bằng Mermaid/PlantUML để lưu trong repo).
- [ ] API docs: OpenAPI cho từng service, gom ở `docs.html` (đã có – cập nhật theo API mới).
- [ ] Báo cáo cuối kỳ: giải thích lựa chọn kiến trúc, database-per-service, Saga vs 2PC, row-lock vs optimistic lock, idempotency.
- [ ] Kịch bản demo 10 phút: luồng thành công → không đủ số dư → OTP sai/hết hạn → chạy concurrency test trực tiếp → mở lịch sử & email.

---

## 4. Đối chiếu với thang điểm

| Tiêu chí | Điểm | Đáp ứng bởi |
|---|---|---|
| 1. UML (Use Case, ERD) | 1.0 | GĐ7 – docs/ |
| 2. Kiến trúc Microservices | 1.5 | Architecture Diagram + database-per-service + internal API (GĐ1, GĐ7) |
| 3. REST API | 1.0 | GĐ3 – URI/method/status chuẩn, validation, error format, OpenAPI |
| 4. Database | 1.0 | GĐ2 – init script, constraint, dữ liệu mẫu |
| 5. Chức năng & Payment workflow | 2.0 | GĐ3 – login, lookup, OTP+email, trừ tiền/gạch nợ/lịch sử/email xác nhận |
| 6. Transaction & Concurrency | 1.5 | Mục 2 – Saga, FOR UPDATE, conditional update, unique index, idempotency + concurrency test |
| 7. UI & Integration | 0.5 | GĐ4 – đủ luồng login → tra cứu → thanh toán → OTP → kết quả/lịch sử |
| 8. Docs, Deploy, Demo | 1.5 | GĐ5 (Docker Compose), GĐ7 (README, kịch bản demo) |
| Nâng cao (mức 10) | — | API Gateway, idempotency, logging/tracing request-id, E2E + concurrency test, MailHog |

## 5. Thứ tự thực hiện đề xuất
1. GĐ1 → GĐ2 (nền tảng, ~2 ngày)
2. GĐ3 (nghiệp vụ + Saga, ~3 ngày)
3. GĐ4 (UI, ~2 ngày) song song GĐ5 (Docker, ~1 ngày)
4. GĐ6 (test, ~2 ngày)
5. GĐ7 (tài liệu, sơ đồ, tập demo, ~2 ngày)

## 6. Trạng thái (đã hoàn thành)
- [x] GĐ1–GĐ2: 5 service, 4 database (`db/init/`), dữ liệu mẫu
- [x] GĐ3: nghiệp vụ, Saga + bù trừ, OTP email, idempotency, job hết hạn/đối soát
- [x] GĐ4: Web UI (`ui/`) + Swagger (`ui/docs.html`)
- [x] GĐ5: `docker-compose.yml`, `scripts/run_local.sh`
- [x] GĐ6: 22 JUnit, 7 unit OTP, 26 tích hợp/đồng thời, E2E Playwright, CI
- [x] GĐ7: README, `docs/THIET_KE.md`, sơ đồ trong `docs/diagrams/`
