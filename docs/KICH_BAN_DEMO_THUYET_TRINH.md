# Kịch bản thuyết trình và demo – iBanking đóng học phí

Tài liệu này dùng khi bảo vệ đồ án. Nó gồm bốn phần:
- Đối chiếu bảng chấm điểm với bằng chứng trong đồ án.
- Lời nói mẫu cho từng phần thuyết trình.
- Các bước demo, mỗi bước kèm thao tác và câu nói.
- Câu hỏi vấn đáp thường gặp.

Thời lượng gợi ý **15 phút**: 5 phút trình bày, 8 phút demo, 2 phút tổng kết. Phần hỏi đáp tính riêng.

---

## 1. Đối chiếu bảng chấm điểm

### 1.1. Các điều kiện giới hạn điểm: đồ án không bị dính điều kiện nào

| Điều kiện giới hạn | Điểm tối đa nếu dính | Bằng chứng đồ án đáp ứng | Cho xem lúc demo |
|---|---|---|---|
| Không khởi chạy và demo được | 4.0 | Chạy cả hệ thống bằng một lệnh `docker compose up` | `docker compose ps`: 8 container `healthy` |
| Chỉ là Monolithic | 6.5 | 5 service, 3 ngôn ngữ, 4 database riêng, gọi nhau qua REST | Sơ đồ kiến trúc, trang `/health` |
| Không có OTP | 7.0 | OTP 6 số gửi qua email, hết hạn 5 phút, sai 5 lần thì khoá | Mailpit nhận mã OTP |
| Không xử lý Transaction/Concurrency | 7.5 | Saga có bù trừ, khoá dòng, cập nhật có điều kiện, idempotency | `scripts/demo_concurrency.py` |
| Không có Microservices Architecture Diagram | 8.0 | Sơ đồ kiến trúc và 9 sơ đồ khác | `docs/diagrams/out/architecture.png` |

### 1.2. Các mức điểm

| Mức | Yêu cầu | Đồ án có gì |
|---|---|---|
| 7.0 – 7.9 | Đủ nghiệp vụ: đăng nhập, tra cứu, thanh toán, OTP/email, cập nhật dữ liệu, lịch sử; service tách rời; có validation và xử lý lỗi | Đủ cả luồng; mọi lỗi trả về cùng một dạng `{"status":"error","error":{"code","message"},"request_id"}`; dữ liệu được kiểm tra ở cả API lẫn ràng buộc trong DB |
| 8.0 – 8.9 | Kiến trúc microservices đúng, REST API thiết kế tốt, transaction đảm bảo nhất quán, demo đủ **hai tình huống concurrency** của đề | URI dạng `/api/v1/...`, dùng đúng HTTP method và status code (201, 409, 422, 423…); Saga; demo hai tình huống bằng script |
| 9.0 – 9.5 | Code chất lượng; phân rõ quyền sở hữu service và dữ liệu; tài liệu API; test tự động; triển khai dễ (Docker Compose); giải thích được các quyết định thiết kế | Mỗi service sở hữu database riêng; Swagger tại `/docs.html`; 22 test JUnit, 35 unit test Python, 34 test tích hợp; Docker Compose; tài liệu `docs/THIET_KE.md` |
| 10 | Chất lượng kỹ thuật nổi bật: tích hợp, test E2E, test concurrency, idempotency, API Gateway, logging/tracing | Có API Gateway; `Idempotency-Key`; `X-Request-ID` xuyên suốt các service; log JSON; E2E bằng Playwright; test concurrency tự động; CI GitHub Actions; nhà cung cấp email bên thứ ba có webhook |

---

## 2. Chuẩn bị trước khi bảo vệ (khoảng 10 phút)

1. Bật Docker Desktop và đợi Docker sẵn sàng.
2. Mở PowerShell tại thư mục đồ án, đưa dữ liệu về trạng thái sạch rồi khởi động:
   ```bash
   docker compose down -v
   ```
   ```bash
   docker compose up -d --build --wait
   ```
   ```bash
   docker compose ps
   ```
3. Chạy thử test một lần để chắc chắn mọi thứ ổn. Kết quả đúng là `33 passed, 1 skipped`:
   ```bash
   python -m pytest tests/integration
   ```
4. Sau khi chạy test xong, **reset dữ liệu lại** để lúc demo dữ liệu sạch:
   ```bash
   docker compose down -v
   ```
   ```bash
   docker compose up -d --wait
   ```
5. Mở sẵn các tab trình duyệt:
   - Tab 1: http://localhost:8000 (Web UI)
   - Tab 2: http://localhost:8025 (Mailpit)
   - Tab 3: http://localhost:8000/docs.html (Swagger)
   - Tab 4: http://localhost:8000/health
6. Mở sẵn ảnh `docs/diagrams/out/architecture.png` và `docs/diagrams/out/seq-payment.png`.
7. Mở sẵn một cửa sổ PowerShell để chạy `scripts/demo_concurrency.py`.
8. Phòng khi demo trực tiếp gặp sự cố: chuẩn bị sẵn ảnh chụp màn hình trong `docs/screenshots/` và kết quả chạy test.

---

## 3. Phần thuyết trình (khoảng 5 phút)

### 3.1. Mở đầu (30 giây)

> "Nhóm em xây dựng phân hệ đóng học phí cho iBanking. Người dùng đăng nhập, tra cứu học phí theo MSSV, xác nhận bằng OTP gửi qua email; hệ thống trừ tiền, gạch nợ và gửi email xác nhận. Trọng tâm của đồ án là ba yêu cầu: kiến trúc microservices, xác thực OTP, và đảm bảo giao dịch đúng khi có nhiều người thao tác cùng lúc."

### 3.2. Kiến trúc (1 phút 30 giây) – mở `architecture.png`

> "Hệ thống gồm 5 service viết bằng 3 ngôn ngữ:
> - **API Gateway** (Python) là cổng duy nhất mở ra ngoài, ở cổng 8000.
> - **Auth Service** (PHP) quản lý tài khoản và số dư.
> - **Fee Service** (PHP) quản lý sinh viên và học phí.
> - **OTP/Notification Service** (FastAPI) sinh OTP và gửi email.
> - **Payment Service** (Java) điều phối giao dịch.
>
> Mỗi service sở hữu một database riêng: `db_auth`, `db_fee`, `db_otp`, `db_payment`. Không service nào được đọc database của service khác. Muốn lấy dữ liệu thì phải gọi REST API nội bộ, kèm khoá `X-Internal-Key`. Gateway chặn mọi đường dẫn `/internal` từ bên ngoài.
>
> Gửi email đi qua một nhà cung cấp bên thứ ba được giả lập, giống cách dùng SendGrid trong thực tế. Nhà cung cấp có API key, giới hạn tần suất, và báo kết quả về qua webhook có chữ ký HMAC."

Nếu được hỏi vì sao dùng nhiều ngôn ngữ:
> "Để chứng minh các service thật sự độc lập: chúng chỉ giao tiếp qua HTTP/JSON, nên mỗi service có thể chọn công nghệ riêng và triển khai riêng."

### 3.3. Luồng thanh toán và Saga (1 phút 30 giây) – mở `seq-payment.png`

> "Một giao dịch chạm vào 4 database nên không thể dùng một transaction ACID chung. Nhóm em chọn **Saga dạng điều phối (orchestration)**, với Payment Service là người điều phối:
> 1. Tạo giao dịch ở trạng thái `PENDING_OTP`.
> 2. Fee Service **giữ chỗ** khoản học phí, để không ai khác thanh toán được.
> 3. Gửi OTP qua email.
> 4. Người dùng nhập OTP. Giao dịch chuyển sang `PROCESSING` bằng compare-and-set, nên hai request xác nhận cùng lúc chỉ một request được xử lý.
> 5. Auth Service trừ tiền, Fee Service gạch nợ, giao dịch thành `SUCCESS`, rồi hệ thống gửi email xác nhận.
>
> Nếu một bước lỗi, hệ thống chạy **bù trừ**: hoàn tiền nếu đã trừ, nhả giữ chỗ học phí, và giao dịch chuyển `FAILED`. Mỗi bước được ghi lại thành nhật ký và hiển thị trên trang kết quả.
>
> Nhóm em không dùng 2PC vì người dùng có thể mất vài phút để nhập OTP; giữ khoá phân tán trong suốt thời gian đó là không khả thi."

### 3.4. Xử lý đồng thời (1 phút) – mở `seq-concurrency.png`

> "Đề bài có hai tình huống tranh chấp.
>
> **Tình huống 1: một tài khoản thanh toán nhiều học phí cùng lúc.** Khi trừ tiền, nhóm em khoá dòng tài khoản bằng `SELECT … FOR UPDATE` và chỉ trừ khi đủ tiền: `UPDATE … WHERE so_du >= so_tien`. Database có thêm ràng buộc `CHECK (so_du >= 0)`. Vì vậy số dư không bao giờ âm.
>
> **Tình huống 2: nhiều người cùng thanh toán một học phí.** Giữ chỗ là một câu `UPDATE … WHERE trang_thai = 'CHUA_THANH_TOAN'` nguyên tử. PostgreSQL bảo đảm chỉ một câu thắng; những người còn lại nhận lỗi `409 FEE_LOCKED`. Một unique index bảo đảm mỗi học phí chỉ có tối đa một giao dịch thành công.
>
> Ngoài ra còn idempotency: header `Idempotency-Key` chống tạo giao dịch trùng khi bấm hai lần, và bảng biến động số dư có ràng buộc unique để không bao giờ trừ tiền hai lần cho một giao dịch."

### 3.5. Bảo mật OTP (30 giây)

> "OTP sinh bằng bộ sinh số ngẫu nhiên an toàn (`secrets`) và chỉ lưu bản băm HMAC-SHA256, không lưu mã gốc. Mã hết hạn sau 5 phút, và giới hạn này được ràng buộc ngay trong database. Nhập sai 5 lần thì OTP bị khoá và giao dịch bị huỷ. Gửi lại OTP phải cách nhau 60 giây."

---

## 4. Phần demo (khoảng 8 phút)

### Bước 1 – Hệ thống đang chạy (30 giây)

Thao tác: chạy `docker compose ps`, rồi mở tab `/health`.
> "Cả 8 container đều healthy: 5 service, nhà cung cấp email, PostgreSQL và Mailpit. Endpoint `/health` của Gateway hỏi lần lượt từng service và báo cả 4 service nghiệp vụ đều UP."

### Bước 2 – Luồng thanh toán thành công (2 phút)

1. Đăng nhập `tuananh` / `123456`.
   > "Thông tin người nộp tiền được lấy từ tài khoản và không cho sửa."
2. Nhập MSSV `52400001`.
   > "Hệ thống gọi Fee Service, tự hiện họ tên sinh viên và số tiền phải đóng. Chỉ được đóng toàn bộ khoản học phí."
3. Chỉ ra nút Xác nhận đang bị khoá, tick đồng ý điều khoản, rồi bấm **Xác nhận giao dịch**.
   > "Nút chỉ bật khi học phí hợp lệ, số dư đủ và đã đồng ý điều khoản."
4. Chuyển sang tab Mailpit, mở email OTP.
   > "OTP 6 số được gửi qua email và có hiệu lực 5 phút."
5. Nhập OTP, xem biên lai "ĐÃ THANH TOÁN".
   > "Trang kết quả hiển thị các bước của Saga: giữ chỗ, xác thực OTP, trừ tiền, gạch nợ. Email xác nhận cũng đã được gửi."
6. Mở trang **Lịch sử**, tab biến động số dư.
   > "Số dư giảm đúng bằng số tiền học phí, và giao dịch được lưu vào lịch sử."
7. Nhập lại MSSV `52400001`.
   > "Học phí này giờ hiện trạng thái đã thanh toán, không thể thanh toán lần hai."

### Bước 3 – Các trường hợp lỗi (1 phút 30 giây)

| Thử | Thao tác | Kết quả cần chỉ ra |
|---|---|---|
| Không đủ tiền | Đăng xuất, đăng nhập `chithanh` / `123456`, nhập MSSV `52400162` | Hệ thống báo số dư không đủ và khoá nút xác nhận |
| MSSV đã đóng | Nhập MSSV `52400116` | Báo học phí đã thanh toán |
| MSSV không tồn tại | Nhập `99999999` | Báo không tìm thấy sinh viên |
| OTP sai | Tạo giao dịch mới, nhập `000000` | Báo "OTP không đúng, còn 4 lần thử"; nhập sai 5 lần thì OTP bị khoá và giao dịch bị huỷ |

Kiểm tra trước buổi demo rằng số dư của `chithanh` (5.000.000) nhỏ hơn học phí của `52400162` (11.200.000). Với dữ liệu mẫu điều này luôn đúng.

### Bước 4 – Bù trừ khi nhà cung cấp email bị lỗi (1 phút, tuỳ chọn)

> "Bây giờ em giả lập nhà cung cấp email bị lỗi để cho thấy cơ chế bù trừ."

1. Đăng nhập `admin` / `admin123`, vào **Quản trị → Tài khoản → Thêm tài khoản**. Tạo tài khoản `demofail`, mật khẩu `123456`, email `demo@fail.test`, số dư `50000000`. Nhà cung cấp giả lập luôn trả lỗi 500 cho địa chỉ đuôi `@fail.test`.
2. Đăng nhập `demofail`, thanh toán cho MSSV `52400203`.
3. Hệ thống báo lỗi dịch vụ email.
   > "Gửi OTP thất bại nên Saga bù trừ: giao dịch chuyển `FAILED` và học phí được **nhả giữ chỗ**."
4. Tra cứu lại MSSV `52400203`.
   > "Học phí vẫn là chưa thanh toán. Người khác vẫn thanh toán bình thường được, không bị khoá vĩnh viễn."
5. Đăng nhập lại `admin`, mở tab **Nhật ký email** để thấy email gửi thất bại, và tab **Giao dịch** để thấy giao dịch `FAILED`.

### Bước 5 – Hai tình huống concurrency của đề (1 phút 30 giây)

Thao tác: chạy script trong PowerShell.
```bash
python scripts/demo_concurrency.py
```
> "**Tình huống 1:** một tài khoản có 30 triệu tạo 6 giao dịch, mỗi giao dịch 10 triệu, rồi gửi **đồng thời** 6 lệnh xác nhận OTP. Kết quả: đúng 3 giao dịch thành công, 3 giao dịch bị từ chối vì không đủ số dư, số dư cuối bằng 0. Số dư không bị âm và không chi vượt.
>
> **Tình huống 2:** 8 tài khoản cùng bấm thanh toán một khoản học phí. Chỉ 1 người giữ chỗ được, 7 người còn lại nhận `FEE_LOCKED`. Cuối cùng học phí được gạch nợ một lần, và chỉ một người bị trừ tiền."

### Bước 6 – Chất lượng kỹ thuật (1 phút 30 giây)

1. **Tài liệu API:** mở tab `/docs.html`.
   > "Toàn bộ API được mô tả theo chuẩn OpenAPI, gồm cả API nội bộ giữa các service."
2. **Gateway chặn API nội bộ:** mở http://localhost:8000/internal/fees/abc trên trình duyệt.
   > "Gateway trả 404. API nội bộ không bao giờ bị lộ ra ngoài."
3. **Truy vết request:** xem log của các service.
   ```bash
   docker compose logs --tail=20 payment-service otp-service
   ```
   > "Mỗi request có một `X-Request-ID` do Gateway sinh ra và truyền qua mọi service. Log ở dạng JSON, nên lọc theo mã này là thấy toàn bộ hành trình của một giao dịch."
4. **Test tự động:** cho xem kết quả test đã chạy lúc chuẩn bị, hoặc chạy lại nếu còn thời gian.
   > "Có 22 test JUnit, 35 unit test Python và 34 test tích hợp, trong đó có test concurrency và test lỗi một phần. Ngoài ra có E2E giao diện bằng Playwright, và CI GitHub Actions chạy tất cả mỗi lần push."

---

## 5. Tổng kết (khoảng 1 phút)

> "Tóm lại, đồ án đáp ứng đủ nghiệp vụ của đề: đăng nhập, tra cứu, thanh toán, OTP qua email, cập nhật dữ liệu và lịch sử giao dịch. Về kiến trúc, có 5 microservice, mỗi service sở hữu database riêng, giao tiếp qua REST và đi qua API Gateway. Về giao dịch, nhóm em dùng Saga có bù trừ và demo đủ hai tình huống tranh chấp. Về chất lượng kỹ thuật, có idempotency, tracing bằng request id, tài liệu OpenAPI, test tích hợp, test concurrency, test E2E, và triển khai bằng một lệnh Docker Compose. Các sơ đồ use case, ERD, kiến trúc, class và sequence nằm trong `docs/diagrams`."

---

## 6. Câu hỏi vấn đáp thường gặp

**Vì sao mỗi service một database? Như vậy khó join dữ liệu.**
> Để các service độc lập: đổi schema của một service không làm hỏng service khác, và có thể triển khai, mở rộng riêng. Dữ liệu cần dùng chung được lấy qua API. Payment Service lưu một bản sao (snapshot) họ tên, MSSV và số tiền tại thời điểm giao dịch, để lịch sử không thay đổi khi dữ liệu gốc thay đổi.

**Không có transaction chung thì làm sao đảm bảo nhất quán?**
> Bằng Saga. Mỗi bước là một transaction cục bộ trong database của service đó. Bước nào lỗi thì chạy bù trừ. Kết quả là tính nhất quán cuối cùng (eventual consistency), với nhật ký từng bước trong bảng `su_kien_giao_dich`.

**Nếu Payment Service bị tắt giữa lúc đã trừ tiền nhưng chưa gạch nợ thì sao?**
> Giao dịch nằm lại ở `PROCESSING`. Job đối soát chạy mỗi 15 giây sẽ phát hiện và hỏi Fee Service xem học phí đã được gạch bởi giao dịch này chưa. Nếu rồi, giao dịch được đánh dấu `SUCCESS`. Nếu chưa, job hoàn tiền và nhả giữ chỗ. Mọi bước đều idempotent nên chạy lại nhiều lần vẫn an toàn.

**Vì sao không dùng 2PC?**
> 2PC giữ khoá trên nhiều database trong suốt thời gian người dùng nhập OTP (tới 5 phút). Nếu bộ điều phối chết, các khoá bị treo. 2PC cũng cần mọi database hỗ trợ giao thức này. Saga không giữ khoá lâu và phù hợp với microservices.

**`SELECT … FOR UPDATE` có làm chậm hệ thống không?**
> Khoá chỉ áp lên **một dòng tài khoản** và chỉ trong vài mili giây lúc trừ tiền. Các tài khoản khác không bị ảnh hưởng. Bên giữ chỗ học phí còn không cần khoá tường minh: chỉ dùng một câu UPDATE có điều kiện.

**Không có `FOR UPDATE` thì chuyện gì xảy ra?**
> Hai giao dịch cùng đọc số dư 10 triệu, cùng thấy đủ tiền và cùng trừ, nên số dư thành âm hoặc bị trừ thiếu (lost update). Điều kiện `WHERE so_du >= so_tien` và ràng buộc `CHECK` là thêm hai lớp bảo vệ nữa.

**Idempotency để làm gì?**
> Mạng có thể lỗi khiến client gửi lại cùng một request. Với `Idempotency-Key`, request lặp lại chỉ nhận về giao dịch cũ, không tạo giao dịch mới. Ở Auth Service, ràng buộc `UNIQUE(ma_gd, loai)` bảo đảm một giao dịch không bao giờ bị trừ tiền hai lần.

**OTP an toàn đến mức nào?**
> Sinh bằng `secrets` (CSPRNG). Chỉ lưu bản băm HMAC kèm pepper, nên lộ database cũng không đọc được mã. Mã hết hạn sau 5 phút, sai 5 lần thì khoá, mỗi giao dịch chỉ có một OTP còn hiệu lực, và gửi lại phải chờ 60 giây.

**JWT được kiểm tra ở đâu? Có phải gọi Auth Service mỗi request không?**
> Không. JWT ký bằng HS256 với một khoá bí mật dùng chung. Mỗi service tự kiểm tra chữ ký (stateless), nên không phụ thuộc vào Auth Service khi xử lý request.

**API Gateway có vai trò gì?**
> Là điểm vào duy nhất: định tuyến tới đúng service, chặn API nội bộ, giới hạn đăng nhập sai (khoá IP sau 10 lần sai trong một phút), gắn `X-Request-ID`, thêm security header, và phục vụ giao diện web.

**Hai người cùng thấy học phí "chưa thanh toán" trên màn hình thì sao?**
> Màn hình chỉ để hiển thị. Quyết định nằm ở câu UPDATE giữ chỗ trong database: chỉ người đầu tiên giữ được, người sau nhận `FEE_LOCKED`. Đây chính là tình huống 2 trong phần demo.

**Người dùng tạo giao dịch rồi bỏ đi, học phí có bị khoá mãi không?**
> Không. Giữ chỗ có thời hạn (6 phút). Job nền chuyển giao dịch quá hạn OTP sang `EXPIRED` và nhả học phí.

**Mở rộng hệ thống (scale) thế nào?**
> Các service không lưu trạng thái trong bộ nhớ, trừ nhà cung cấp email giả lập, nên có thể chạy nhiều bản sau một load balancer. Tính đúng đắn khi chạy đồng thời dựa vào database chứ không dựa vào khoá trong bộ nhớ, nên chạy nhiều bản vẫn đúng.

**Hệ thống được kiểm thử thế nào?**
> Có bốn loại test:
> - Unit test cho logic Saga, dùng repository trong bộ nhớ và các service giả.
> - Unit test cho OTP, JWT và webhook.
> - Test tích hợp chạy qua Gateway trên hệ thống thật, gồm cả hai tình huống concurrency và các tình huống lỗi một phần.
> - E2E giao diện bằng Playwright.
>
> CI tự chạy tất cả bằng Docker Compose.

---

## 7. Nếu demo gặp sự cố

| Sự cố | Xử lý nhanh |
|---|---|
| Container không lên | `docker compose up -d --build --force-recreate --wait`; nếu vẫn lỗi thì xem `docker compose logs <tên service>` |
| Không nhận được OTP | Kiểm tra tab Mailpit; bấm "Gửi lại OTP" sau 60 giây |
| Lỗi `EMAIL_PROVIDER_UNAVAILABLE` | Tạm thêm `EMAIL_TRANSPORT=smtp` vào `.env` rồi chạy `docker compose up -d --wait` |
| Dữ liệu rối sau khi thử nhiều lần | `docker compose down -v` rồi `docker compose up -d --wait` (mất khoảng 30 giây) |
| Không demo trực tiếp được | Dùng ảnh trong `docs/screenshots/`, các sơ đồ, và kết quả chạy test đã chuẩn bị |
