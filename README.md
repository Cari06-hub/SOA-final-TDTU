# iBanking – Phân hệ đóng học phí (TDTU, Kiến trúc hướng dịch vụ)

Hệ thống cho phép khách hàng iBanking nộp học phí cho sinh viên TDTU: tra cứu học phí theo MSSV, xác thực bằng OTP gửi qua email, trừ tiền, gạch nợ và gửi email xác nhận.
Hệ thống gồm **5 microservice viết bằng 3 ngôn ngữ** (cộng thêm một nhà cung cấp email bên thứ ba được giả lập), mỗi service có database riêng (database-per-service). Các bước thanh toán chạy theo mô hình **Saga có bù trừ**, kèm các cơ chế chống tranh chấp đồng thời.

![Kiến trúc](docs/diagrams/out/architecture.png)

## Các service

| Service | Công nghệ | Cổng | Database | Trách nhiệm |
|---|---|---|---|---|
| API Gateway | Python 3 (`ThreadingHTTPServer`) | 8000 | – | Định tuyến `/api/v1/*`, chặn `/internal/*`, chống dò mật khẩu, X-Request-ID, phục vụ Web UI |
| Auth Service | PHP 8.3 + PDO | 8001 | `db_auth` | Đăng nhập (JWT), tài khoản, số dư, trừ tiền/hoàn tiền, biến động số dư |
| Fee Service | PHP 8.3 + PDO | 8002 | `db_fee` | Sinh viên, học phí, giữ chỗ (hold), gạch nợ (settle), nhả giữ chỗ (release) |
| OTP / Notification | Python FastAPI | 8003 | `db_otp` | Sinh và xác thực OTP (băm HMAC, hết hạn sau 5 phút, tối đa 5 lần sai), gửi email qua nhà cung cấp, nhận webhook, API nhật ký email có JWT |
| Payment Service | Java 17 (HttpServer, HikariCP, Jackson) | 8004 | `db_payment` | Điều phối Saga, giao dịch, lịch sử, job tự huỷ giao dịch quá hạn và đối soát |
| Mock Email Provider | Python FastAPI | 9000 | – (bộ nhớ) | Nhà cung cấp email **bên thứ ba** giả lập: API key, giới hạn tần suất (429), Idempotency-Key, gửi kết quả về qua webhook |

Hạ tầng đi kèm: PostgreSQL 16 và Mailpit (hộp thư giả để xem email OTP khi chạy demo).

## Chạy bằng Docker (khuyến nghị)

```bash
cp .env.example .env
```

```bash
docker compose up --build
```

| Địa chỉ | Nội dung |
|---|---|
| http://localhost:8000 | Web UI (đăng nhập → thanh toán → OTP → kết quả) |
| http://localhost:8000/docs.html | Tài liệu API (Swagger UI, file `ui/openapi.yaml`) |
| http://localhost:8000/health | Tình trạng tất cả service |
| http://localhost:8025 | Mailpit: hộp thư nhận email OTP và email xác nhận |
| http://localhost:9000/docs | Swagger của Mock Email Provider (nhà cung cấp email giả lập) |

Luồng email: OTP Service → (REST, `X-API-Key`, `Idempotency-Key`) → Mock Email Provider → SMTP (Mailpit) → webhook `email.delivered` quay về qua Gateway. Muốn OTP Service gửi thẳng SMTP như cũ thì đặt `EMAIL_TRANSPORT=smtp`.

Để gửi email thật qua Gmail, sửa `SMTP_*` trong `.env` theo hướng dẫn trong `.env.example` (cần App Password của Google). File `.env` không được commit.

Muốn đưa dữ liệu về trạng thái ban đầu thì xoá volume: `docker compose down -v`.

## Chạy không cần Docker (Linux/macOS)

Cần cài sẵn: PostgreSQL ở cổng 5433, PHP 8.3 có `pdo_pgsql`, Python 3.11 trở lên, Java 17 và Maven.

```bash
pip install -r services/otp_service/requirements.txt aiosmtpd
```

```bash
./scripts/run_local.sh reset-db
```

```bash
./scripts/run_local.sh start
```

Lệnh `start` build Payment Service, chạy 5 service, cùng `tools/mail_sink.py` (hộp thư giả tương thích Mailpit ở cổng 8025). Dùng `status` để xem tình trạng, `stop` để dừng; log nằm trong `.run/`.

## Tài khoản demo

| Tài khoản | Mật khẩu | Số dư | Vai trò |
|---|---|---|---|
| `admin` | `admin123` | 100.000.000 | ADMIN (trang quản trị `/admin.html`) |
| `tuananh` | `123456` | 50.000.000 | USER |
| `huyhoang` | `123456` | 30.000.000 | USER |
| `chithanh` | `123456` | 5.000.000 | USER (thiếu tiền với phần lớn khoản học phí) |
| `phuhuynh` | `123456` | 200.000.000 | USER |

Các MSSV mẫu: `52400101` … `52400204`. MSSV `52400116` đã đóng học phí; `52400204` có hai khoản học phí (hệ thống luôn đưa ra khoản đến hạn sớm nhất).

## Luồng nghiệp vụ

1. Đăng nhập; thông tin người nộp tiền (họ tên, SĐT, email) được điền sẵn và không sửa được.
2. Nhập MSSV; hệ thống tự hiện họ tên sinh viên và số tiền cần nộp. Chỉ được nộp **toàn bộ** khoản học phí.
3. Khi học phí hợp lệ, số dư đủ và đã đồng ý điều khoản thì nút **Xác nhận giao dịch** mới bật.
4. Hệ thống giữ chỗ khoản học phí và gửi OTP 6 số qua email. OTP hết hạn sau 5 phút, có thể gửi lại sau 60 giây.
5. Khi OTP đúng: trừ tiền, gạch nợ, ghi lịch sử, rồi gửi email xác nhận giao dịch.

| Đăng nhập | Thanh toán | OTP | Kết quả |
|---|---|---|---|
| ![](docs/screenshots/01-login.png) | ![](docs/screenshots/02-payment-form.png) | ![](docs/screenshots/03-otp.png) | ![](docs/screenshots/04-result-success.png) |

## Giao dịch và xử lý đồng thời

Thiết kế chi tiết nằm ở [docs/THIET_KE.md](docs/THIET_KE.md). Tóm tắt:

- **Saga điều phối bởi Payment Service.** Thứ tự các bước: giữ chỗ học phí → gửi OTP → (OTP đúng) trừ tiền → gạch nợ → SUCCESS. Bước nào lỗi thì chạy bù trừ (hoàn tiền, nhả giữ chỗ) và giao dịch chuyển sang FAILED. Mỗi bước được ghi vào `su_kien_giao_dich` và hiển thị trên trang kết quả.
- **Kịch bản 1: một tài khoản trả nhiều học phí cùng lúc.** Khi trừ tiền, hệ thống dùng `SELECT … FOR UPDATE` kèm `UPDATE … WHERE so_du_kha_dung >= so_tien`, và database có ràng buộc `CHECK (so_du_kha_dung >= 0)`. Vì vậy số dư không bao giờ âm.
- **Kịch bản 2: nhiều người cùng trả một học phí.** Lệnh giữ chỗ là một câu `UPDATE … WHERE trang_thai='CHUA_THANH_TOAN'` nguyên tử, nên chỉ một giao dịch giữ được chỗ; những giao dịch khác nhận `409 FEE_LOCKED`. Unique index `ux_gd_success_ma_hp` là chốt chặn cuối cùng.
- **Idempotency.** Header `Idempotency-Key` chống tạo trùng giao dịch khi bấm hai lần. Ledger có `UNIQUE(ma_gd, loai)` nên không trừ tiền hai lần. Việc xác nhận lại một giao dịch đã thành công trả về kết quả cũ.
- **OTP.** Sinh bằng `secrets` (CSPRNG) và lưu dưới dạng HMAC-SHA256, không lưu bản rõ. Database có CHECK giới hạn hạn dùng tối đa 5 phút. Mỗi giao dịch chỉ có một OTP còn hiệu lực, và OTP còn hiệu lực là duy nhất. Sai 5 lần thì OTP bị khoá.
- **Job nền** (chạy mỗi 15 giây): huỷ các giao dịch chờ OTP quá hạn và đối soát các giao dịch bị kẹt ở trạng thái PROCESSING.

Xem trực tiếp hai kịch bản tranh chấp: `python3 scripts/demo_concurrency.py` (cần stack đang chạy).

## Kiểm thử

| Loại | Lệnh | Số test |
|---|---|---|
| Unit Payment (JUnit 5) | `cd services/payment_service && mvn test` | 22 |
| Unit OTP: OTP, JWT, client nhà cung cấp email, webhook (pytest) | `python3 -m pytest services/otp_service/tests` | 28 |
| Unit Mock Email Provider (pytest) | `python3 -m pytest services/email_provider/tests` | 7 |
| Tích hợp, đồng thời và end-to-end thông báo (qua Gateway) | `python3 -m pytest tests/integration` | 34 |
| E2E giao diện (Playwright) | `NODE_PATH=$(npm root -g) node tests/e2e/ui-flow.js` | 1 luồng, 6 ảnh chụp |

Test tích hợp và E2E cần stack đang chạy. CI chạy toàn bộ trong `.github/workflows/ci.yml`.

## Áp dụng tài liệu FastAPI (Unit 18–22)

| Unit | Nội dung | Hiện thực trong đồ án |
|---|---|---|
| 18 – JWT Authentication | Token HS256, dependency kiểm tra token, phân quyền theo `role` (401/403) | `services/otp_service/app/security.py`: `get_current_user`, `get_current_admin` (python-jose); API `/api/v1/notifications/me`, `/api/v1/notifications`, `/api/v1/notifications/stats` |
| 19 – Microservices giao tiếp | Gọi REST giữa các service bằng `httpx`, timeout, xử lý 503/502 | `app/email_provider.py`: timeout, thử lại, chuẩn hoá lỗi 503/502/429; Payment Service gọi các service khác qua REST nội bộ |
| 20 – Tích hợp bên thứ ba | API key trong biến môi trường, ánh xạ model, 429, idempotency, webhook | `services/email_provider/` (nhà cung cấp giả lập) + `POST /webhooks/email-provider` (ký HMAC, chống phát lại, xử lý trùng sự kiện) |
| 21 – Container hoá | Dockerfile từng service, Docker Compose, gọi nhau bằng tên service, cấu hình qua biến môi trường | `docker-compose.yml`, `services/*/Dockerfile`, các biến `*_SERVICE_URL`, `EMAIL_PROVIDER_URL` |
| 22 – Tích hợp & kiểm thử E2E | Kiểm thử cả luồng, lỗi một phần (partial failure) | `tests/integration/test_notifications.py`: email được giao, email bị trả về, nhà cung cấp lỗi → giao dịch thất bại và học phí được nhả; email xác nhận lỗi không huỷ thanh toán |

## Sơ đồ

Mã nguồn PlantUML nằm trong `docs/diagrams/*.puml`, ảnh đã render nằm trong `docs/diagrams/out/` (PNG và SVG).

| Sơ đồ | File |
|---|---|
| Use case | [use-case.png](docs/diagrams/out/use-case.png) |
| ERD (database-per-service) | [erd.png](docs/diagrams/out/erd.png) |
| Kiến trúc microservices | [architecture.png](docs/diagrams/out/architecture.png) |
| Class – domain | [class-domain.png](docs/diagrams/out/class-domain.png) |
| Class – Payment Service | [class-payment-service.png](docs/diagrams/out/class-payment-service.png) |
| Sequence – đăng nhập và tra cứu | [seq-login-lookup.png](docs/diagrams/out/seq-login-lookup.png) |
| Sequence – thanh toán thành công | [seq-payment.png](docs/diagrams/out/seq-payment.png) |
| Sequence – lỗi và bù trừ | [seq-compensation.png](docs/diagrams/out/seq-compensation.png) |
| Sequence – tranh chấp đồng thời | [seq-concurrency.png](docs/diagrams/out/seq-concurrency.png) |
| State – vòng đời giao dịch | [state-transaction.png](docs/diagrams/out/state-transaction.png) |

Render lại sau khi sửa (cần Java và Graphviz):

```bash
cd docs/diagrams && java -jar plantuml.jar -charset UTF-8 -tpng -o out *.puml
```

## Cấu trúc thư mục

```
gateway/              API Gateway (Python)
services/auth_service PHP – tài khoản, số dư
services/fee_service  PHP – sinh viên, học phí
services/otp_service  FastAPI – OTP, email
services/payment_service  Java – Saga, giao dịch
services/email_provider   FastAPI – nhà cung cấp email bên thứ ba (giả lập)
ui/                   Web UI (HTML/CSS/JS) + openapi.yaml
db/init/              Script tạo 4 database + dữ liệu mẫu
tests/                Tích hợp, đồng thời, E2E
scripts/              run_local.sh, demo_concurrency.py
docs/                 Thiết kế, đề bài (DE_BAI.md), kế hoạch, sơ đồ, ảnh chụp
giua_ky/              Tài liệu giai đoạn giữa kỳ: báo cáo Word, draw.io, ôn tập vấn đáp
```

> Thư mục `giua_ky/` chỉ chứa tài liệu của bài giữa kỳ, mô tả mã nguồn lúc giữa kỳ (commit `9fc960a`). Mã nguồn hiện tại ở gốc repo là bản final.
