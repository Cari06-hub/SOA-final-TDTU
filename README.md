# iBanking TDTU – Phân hệ đóng học phí

Đồ án cuối kỳ môn **Kiến trúc hướng dịch vụ (SOA)**, Đại học Tôn Đức Thắng.

Khách hàng iBanking dùng hệ thống để nộp học phí cho sinh viên. Các bước gồm:

1. Tra cứu học phí theo MSSV.
2. Xác thực giao dịch bằng mã OTP gửi qua email.
3. Hệ thống trừ tiền, gạch nợ học phí và gửi email xác nhận.

Hệ thống gồm 5 microservice viết bằng 3 ngôn ngữ (Python, PHP, Java), cộng thêm một nhà cung cấp email bên thứ ba được giả lập. Mỗi service có database riêng (database-per-service). Thanh toán chạy theo mô hình **Saga có bù trừ**, và có cơ chế chống tranh chấp khi nhiều giao dịch xảy ra cùng lúc.

![Sơ đồ kiến trúc microservices](docs/diagrams/out/architecture.png)

## Mục lục

1. [Kiến trúc](#1-kiến-trúc)
2. [Chạy nhanh bằng Docker](#2-chạy-nhanh-bằng-docker)
3. [Tài khoản và dữ liệu demo](#3-tài-khoản-và-dữ-liệu-demo)
4. [Luồng nghiệp vụ](#4-luồng-nghiệp-vụ)
5. [Giao dịch và xử lý đồng thời](#5-giao-dịch-và-xử-lý-đồng-thời)
6. [Gửi email](#6-gửi-email)
7. [API](#7-api)
8. [Kiểm thử](#8-kiểm-thử)
9. [Áp dụng nội dung môn học (FastAPI Unit 18–22)](#9-áp-dụng-nội-dung-môn-học-fastapi-unit-1822)
10. [Sơ đồ thiết kế](#10-sơ-đồ-thiết-kế)
11. [Chạy không dùng Docker](#11-chạy-không-dùng-docker-linuxmacos)
12. [Xử lý sự cố](#12-xử-lý-sự-cố)
13. [Cấu trúc thư mục](#13-cấu-trúc-thư-mục)

## 1. Kiến trúc

| Service | Công nghệ | Cổng | Database | Trách nhiệm |
|---|---|---|---|---|
| API Gateway | Python 3 | **8000** (mở ra ngoài) | – | Điểm vào duy nhất từ bên ngoài: định tuyến `/api/v1/*`, chặn `/internal/*`, chống dò mật khẩu, gắn `X-Request-ID`, phục vụ Web UI, nhận webhook |
| Auth Service | PHP 8.3 + PDO | 8001 | `db_auth` | Đăng nhập (JWT), tài khoản, số dư, trừ tiền và hoàn tiền, biến động số dư |
| Fee Service | PHP 8.3 + PDO | 8002 | `db_fee` | Sinh viên, học phí; giữ chỗ (hold), gạch nợ (settle), nhả giữ chỗ (release) |
| OTP / Notification | Python FastAPI | 8003 | `db_otp` | Sinh và xác thực OTP, gửi email qua nhà cung cấp, nhận webhook, API nhật ký email (có JWT) |
| Payment Service | Java 17 (HikariCP, Jackson) | 8004 | `db_payment` | Điều phối Saga, giao dịch, lịch sử; job nền huỷ giao dịch quá hạn và đối soát |
| Mock Email Provider | Python FastAPI | 9000 (chỉ nội bộ) | – (lưu trong bộ nhớ) | Giả lập nhà cung cấp email bên thứ ba: API key, giới hạn tần suất, Idempotency-Key, webhook |

Hạ tầng đi kèm:
- **PostgreSQL 16:** máy host truy cập qua cổng 5433.
- **Mailpit:** hộp thư giả để xem email OTP, tại cổng 8025.

Các nguyên tắc chính:
- Các service gọi nhau qua REST nội bộ, kèm header `X-Internal-Key`. Gateway chặn mọi request từ bên ngoài vào `/internal/*`.
- Không có khoá ngoại giữa các database. Tính nhất quán giữa các service được bảo đảm bằng Saga.
- Mọi cấu hình đọc từ biến môi trường (file `.env`). Không có bí mật nào nằm trong mã nguồn.

## 2. Chạy nhanh bằng Docker

Yêu cầu: Docker Desktop (hoặc Docker Engine có Compose v2) và Git.

Tải mã nguồn:
```bash
git clone https://github.com/Cari06-hub/SOA-final-TDTU.git
```
```bash
cd SOA-final-TDTU
```
```bash
git checkout dev
```

Tạo file cấu hình. Trên Windows PowerShell, thay `cp` bằng `copy`:
```bash
cp .env.example .env
```

Build và khởi động. Lần đầu mất vài phút:
```bash
docker compose up -d --build --wait
```

Kiểm tra cả 8 container đều ở trạng thái `healthy`:
```bash
docker compose ps
```

| Địa chỉ | Nội dung |
|---|---|
| http://localhost:8000 | Web UI |
| http://localhost:8000/docs.html | Tài liệu API (Swagger UI) |
| http://localhost:8000/health | Tình trạng các service |
| http://localhost:8025 | Mailpit: hộp thư nhận email OTP và email xác nhận |

Dừng hệ thống:
```bash
docker compose down
```

Dừng và xoá dữ liệu, đưa về trạng thái ban đầu:
```bash
docker compose down -v
```

## 3. Tài khoản và dữ liệu demo

| Tài khoản | Mật khẩu | Số dư (VNĐ) | Ghi chú |
|---|---|---|---|
| `admin` | `admin123` | 100.000.000 | Quản trị viên, vào được trang `/admin.html` |
| `tuananh` | `123456` | 50.000.000 | |
| `huyhoang` | `123456` | 30.000.000 | |
| `chithanh` | `123456` | 5.000.000 | Dùng để thử trường hợp không đủ số dư |
| `phuhuynh` | `123456` | 200.000.000 | |

Có 8 sinh viên mẫu:

| MSSV | Học phí cần nộp (VNĐ) | Ghi chú |
|---|---|---|
| `52400001` | 12.500.000 | Dùng cho demo thanh toán thành công |
| `52400116` | – | Đã đóng học phí |
| `52400162` | 11.200.000 | `chithanh` không đủ tiền để nộp |
| `52400200` | 18.000.000 | |
| `52400201` | 9.500.000 | |
| `52400202` | 21.000.000 | |
| `52400203` | 13.500.000 | |
| `52400204` | 7.500.000 + 8.000.000 | Có hai khoản; hệ thống luôn đưa ra khoản đến hạn sớm nhất (7.500.000) |

## 4. Luồng nghiệp vụ

1. **Đăng nhập.** Thông tin người nộp tiền (họ tên, số điện thoại, email) được điền sẵn và không sửa được.
2. **Tra cứu.** Nhập MSSV, hệ thống tự hiện họ tên sinh viên và số tiền cần nộp. Chỉ được nộp **toàn bộ** khoản học phí.
3. **Xác nhận.** Nút **Xác nhận giao dịch** chỉ bật khi học phí hợp lệ, số dư đủ và người dùng đã đồng ý điều khoản.
4. **Nhận OTP.** Hệ thống giữ chỗ khoản học phí và gửi mã OTP 6 số qua email. Mã hết hạn sau 5 phút; có thể yêu cầu gửi lại sau 60 giây.
5. **Hoàn tất.** Khi OTP đúng, hệ thống trừ tiền, gạch nợ, lưu lịch sử, hiện biên lai "ĐÃ THANH TOÁN" và gửi email xác nhận.

| Đăng nhập | Thanh toán | Nhập OTP | Kết quả |
|---|---|---|---|
| ![](docs/screenshots/01-login.png) | ![](docs/screenshots/02-payment-form.png) | ![](docs/screenshots/03-otp.png) | ![](docs/screenshots/04-result-success.png) |

Các trang khác:
- `/history.html`: lịch sử giao dịch và biến động số dư.
- `/admin.html`: quản lý tài khoản, sinh viên, học phí và xem toàn bộ giao dịch.

## 5. Giao dịch và xử lý đồng thời

Phần trình bày chi tiết nằm trong [docs/THIET_KE.md](docs/THIET_KE.md).

| Vấn đề | Cách giải quyết |
|---|---|
| Giao dịch trải trên nhiều database | **Saga** do Payment Service điều phối: giữ chỗ học phí → gửi OTP → (OTP đúng) trừ tiền → gạch nợ → `SUCCESS`. Nếu một bước lỗi, hệ thống chạy bù trừ (hoàn tiền, nhả giữ chỗ) rồi chuyển giao dịch sang `FAILED`. Mỗi bước được ghi vào bảng `su_kien_giao_dich`. |
| Một tài khoản trả nhiều học phí cùng lúc | Khoá dòng tài khoản bằng `SELECT … FOR UPDATE` và trừ tiền bằng `UPDATE … WHERE so_du_kha_dung >= so_tien`. Database có thêm `CHECK (so_du_kha_dung >= 0)`. Kết quả: số dư không bao giờ âm. |
| Nhiều người trả cùng một học phí | Giữ chỗ bằng một câu `UPDATE … WHERE trang_thai = 'CHUA_THANH_TOAN'` nguyên tử, nên chỉ một người giữ được, những người khác nhận `409 FEE_LOCKED`. Unique index `ux_gd_success_ma_hp` là chốt chặn cuối. |
| Bấm xác nhận hai lần, gửi lại request | Header `Idempotency-Key`; ledger có `UNIQUE(ma_gd, loai)`; xác nhận lại một giao dịch đã thành công chỉ trả về kết quả cũ. |
| Người dùng bỏ ngang, service chết giữa chừng | Job nền chạy mỗi 15 giây: huỷ giao dịch chờ OTP quá hạn và đối soát giao dịch bị kẹt ở `PROCESSING`. |
| Bảo mật OTP | Sinh bằng CSPRNG, chỉ lưu bản băm HMAC-SHA256. Mã hết hạn sau 5 phút (có ràng buộc trong database), sai 5 lần thì bị khoá, gửi lại phải chờ 60 giây. |

Xem trực tiếp hai kịch bản tranh chấp (cần hệ thống đang chạy):
```bash
python scripts/demo_concurrency.py
```
Kết quả mong đợi:
- **Kịch bản 1:** 6 giao dịch từ một tài khoản chỉ đủ tiền cho 3. Đúng 3 giao dịch thành công, số dư cuối bằng 0.
- **Kịch bản 2:** 8 người cùng trả một khoản học phí. Chỉ 1 người giữ chỗ được, và chỉ 1 người bị trừ tiền.

## 6. Gửi email

Luồng gửi email:
1. OTP Service gọi Mock Email Provider qua REST, kèm `X-API-Key` và `Idempotency-Key`.
2. Mock Email Provider chuyển email sang SMTP (mặc định là Mailpit).
3. Mock Email Provider báo kết quả về qua webhook `email.delivered` hoặc `email.bounced`. Webhook có chữ ký HMAC và đi qua Gateway.

Cấu hình trong file `.env`:

| Muốn | Cấu hình |
|---|---|
| Xem email trong Mailpit (mặc định) | Giữ nguyên `.env.example` |
| OTP Service gửi thẳng qua SMTP, không qua nhà cung cấp | `EMAIL_TRANSPORT=smtp` |
| Gửi email thật qua Gmail | Đặt các biến `SMTP_*` theo hướng dẫn trong `.env.example` (cần bật xác thực 2 bước và tạo App Password), rồi đổi email của tài khoản demo trong trang quản trị thành email thật |

Không commit file `.env`; file này đã có trong `.gitignore`.

## 7. API

Mọi API công khai đi qua Gateway tại `http://localhost:8000`. Đặc tả đầy đủ, gồm cả API nội bộ, nằm trong [ui/openapi.yaml](ui/openapi.yaml) và xem được tại `/docs.html`.

| Method | Đường dẫn | Mô tả |
|---|---|---|
| POST | `/api/v1/auth/login` | Đăng nhập, nhận JWT |
| GET | `/api/v1/users/me` | Thông tin người nộp tiền và số dư |
| GET | `/api/v1/users/me/balance-history` | Biến động số dư |
| GET | `/api/v1/students/{mssv}` | Tra cứu sinh viên và học phí |
| POST | `/api/v1/payments` | Tạo giao dịch và gửi OTP (header `Idempotency-Key`) |
| GET | `/api/v1/payments` | Lịch sử giao dịch |
| GET | `/api/v1/payments/{ma_gd}` | Chi tiết giao dịch và các bước Saga |
| POST | `/api/v1/payments/{ma_gd}/confirm` | Xác nhận OTP và thực hiện thanh toán |
| POST | `/api/v1/payments/{ma_gd}/otp/resend` | Gửi lại OTP |
| POST | `/api/v1/payments/{ma_gd}/cancel` | Huỷ giao dịch |
| GET | `/api/v1/notifications/me` | Nhật ký email của tôi |
| GET/POST/PATCH/DELETE | `/api/v1/users…`, `/api/v1/students…`, `/api/v1/fees…` | Quản trị (chỉ ADMIN) |
| GET | `/health` | Tình trạng các service |

Mọi lỗi trả về cùng một dạng:
```json
{"status": "error", "error": {"code": "FEE_LOCKED", "message": "..."}, "request_id": "..."}
```

## 8. Kiểm thử

Cài thư viện cho test:
```bash
pip install -r tests/requirements.txt
```

| Loại test | Lệnh | Số test |
|---|---|---|
| Unit – Payment Service (JUnit 5) | `cd services/payment_service && mvn test` | 22 |
| Unit – OTP Service: OTP, JWT, client nhà cung cấp, webhook | `python -m pytest services/otp_service/tests` | 28 |
| Unit – Mock Email Provider | `python -m pytest services/email_provider/tests` | 7 |
| Tích hợp, đồng thời, luồng thông báo (qua Gateway) | `python -m pytest tests/integration` | 34 |
| E2E giao diện (Playwright, Node.js) | `NODE_PATH=$(npm root -g) node tests/e2e/ui-flow.js` | 1 luồng, 6 ảnh chụp |

- Test tích hợp và E2E cần hệ thống đang chạy.
- Khi chạy bằng Docker, kết quả đúng là `33 passed, 1 skipped`. Test bị bỏ qua (`test_provider_idempotency_key_prevents_duplicate_email`) phải gọi thẳng vào nhà cung cấp email, mà service này chỉ có trong mạng nội bộ. Phần idempotency của nhà cung cấp vẫn được kiểm bằng unit test.
- CI (GitHub Actions) chạy toàn bộ các bước trên trong `.github/workflows/ci.yml`.

## 9. Áp dụng nội dung môn học (FastAPI Unit 18–22)

| Unit | Nội dung | Hiện thực trong đồ án |
|---|---|---|
| 18 – JWT Authentication | Token HS256, dependency kiểm tra token, phân quyền theo `role` (401/403) | `services/otp_service/app/security.py`: `get_current_user`, `get_current_admin`; API `/api/v1/notifications/me`, `/api/v1/notifications`, `/api/v1/notifications/stats` |
| 19 – Giao tiếp giữa microservices | Gọi REST giữa các service bằng `httpx`, timeout, xử lý 503/502 | `app/email_provider.py`: timeout, thử lại, chuẩn hoá lỗi 503/502/429; Payment Service gọi các service khác qua REST nội bộ |
| 20 – Tích hợp dịch vụ bên thứ ba | API key trong biến môi trường, ánh xạ model, 429, idempotency, webhook | `services/email_provider/` (nhà cung cấp giả lập) và `POST /webhooks/email-provider` (ký HMAC, chống phát lại, bỏ qua sự kiện trùng) |
| 21 – Container hoá | Dockerfile cho từng service, Docker Compose, gọi nhau bằng tên service, cấu hình qua biến môi trường | `docker-compose.yml`, `services/*/Dockerfile`, các biến `*_SERVICE_URL`, `EMAIL_PROVIDER_URL` |
| 22 – Tích hợp và kiểm thử E2E | Kiểm thử cả luồng, lỗi một phần (partial failure) | `tests/integration/test_notifications.py`: email giao thành công, email bị trả về; nhà cung cấp lỗi thì giao dịch thất bại và học phí được nhả; email xác nhận lỗi không huỷ thanh toán |

## 10. Sơ đồ thiết kế

Mã nguồn sơ đồ (PlantUML) nằm trong `docs/diagrams/*.puml`. Ảnh đã render (PNG và SVG) nằm trong `docs/diagrams/out/`.

| Sơ đồ | Ảnh |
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

Render lại sau khi sửa. Cần Java, Graphviz và file `plantuml.jar` tải từ plantuml.com:
```bash
cd docs/diagrams && java -jar plantuml.jar -charset UTF-8 -tpng -o out *.puml
```

## 11. Chạy không dùng Docker (Linux/macOS)

Yêu cầu: PostgreSQL (mặc định ở cổng 5432, tài khoản `postgres` / `123456`), PHP 8.3 có `pdo_pgsql`, Python 3.11 trở lên, Java 17 và Maven.

Lưu ý: không dùng `.env` sao chép từ `.env.example` khi chạy theo cách này, vì file đó trỏ SMTP tới `mailpit`, một tên chỉ tồn tại trong mạng Docker. Nếu DB của bạn khác mặc định, đặt các biến `DB_PORT`, `DB_PASSWORD` trước khi chạy script.

Tạo lại 4 database và dữ liệu mẫu:
```bash
./scripts/run_local.sh reset-db
```

Khởi động toàn bộ:
```bash
./scripts/run_local.sh start
```

Lệnh `start` tự cài thư viện Python còn thiếu, build Payment Service, rồi chạy cả 6 service cùng `tools/mail_sink.py`. `mail_sink.py` là hộp thư giả tương thích Mailpit, chạy ở cổng 8025. Dùng `./scripts/run_local.sh status` để xem tình trạng và `./scripts/run_local.sh stop` để dừng. Log nằm trong thư mục `.run/`.

## 12. Xử lý sự cố

| Hiện tượng | Nguyên nhân thường gặp | Cách xử lý |
|---|---|---|
| Test hoặc script báo `connection refused` ở cổng 8000 | Hệ thống chưa chạy | `docker compose up -d --wait` rồi kiểm tra `docker compose ps` |
| Tạo giao dịch báo `EMAIL_PROVIDER_UNAVAILABLE` | OTP Service không gọi được Mock Email Provider | `docker compose up -d --build --force-recreate --wait`; xem log bằng `docker compose logs otp-service email-provider` |
| `docker compose up` báo lỗi cổng (`ports are not available`) | Cổng 8000, 8025 hoặc 5433 đang bị chương trình hoặc container khác chiếm | Tìm chương trình chiếm cổng: trên Windows dùng `netstat -ano \| findstr :8000`; với container khác dùng `docker ps --filter publish=8000` |
| Không thấy email OTP | Đang xem nhầm hộp thư, hoặc cấu hình SMTP sai | Mở http://localhost:8025; nếu dùng Gmail, kiểm tra App Password và email của tài khoản |
| Dữ liệu bị rối sau nhiều lần test | Test tạo thêm tài khoản và học phí mới | `docker compose down -v` rồi chạy lại |

## 13. Cấu trúc thư mục

```
gateway/                    API Gateway (Python)
services/auth_service/      PHP – tài khoản, số dư
services/fee_service/       PHP – sinh viên, học phí
services/otp_service/       FastAPI – OTP, email, webhook
services/payment_service/   Java – Saga, giao dịch
services/email_provider/    FastAPI – nhà cung cấp email bên thứ ba (giả lập)
ui/                         Web UI (HTML/CSS/JS) và openapi.yaml
db/init/                    Script tạo 4 database và dữ liệu mẫu
tests/integration/          Test tích hợp, đồng thời, thông báo
tests/e2e/                  Test giao diện (Playwright)
scripts/                    run_local.sh, demo_concurrency.py
tools/                      mail_sink.py (hộp thư giả khi chạy không dùng Docker)
docs/                       Đề bài, thiết kế, kế hoạch, sơ đồ, ảnh chụp màn hình
giua_ky/                    Tài liệu giai đoạn giữa kỳ (báo cáo Word, draw.io, ôn tập vấn đáp)
docker-compose.yml          Khởi chạy toàn bộ hệ thống
.env.example                Mẫu cấu hình
```

Tài liệu liên quan:
- [docs/DE_BAI.md](docs/DE_BAI.md): đề bài.
- [docs/THIET_KE.md](docs/THIET_KE.md): thiết kế chi tiết và đối chiếu với tiêu chí chấm.
- [docs/KICH_BAN_DEMO_THUYET_TRINH.md](docs/KICH_BAN_DEMO_THUYET_TRINH.md): kịch bản thuyết trình, demo và câu hỏi vấn đáp.
- [giua_ky/](giua_ky/): tài liệu bài giữa kỳ. Thư mục này mô tả mã nguồn ở thời điểm giữa kỳ (commit `9fc960a`); mã nguồn hiện tại ở gốc repo là bản cuối kỳ.
