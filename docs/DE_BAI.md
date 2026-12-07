# DỰ ÁN GIỮA KỲ: PHÂN HỆ ĐÓNG HỌC PHÍ CỦA ỨNG DỤNG iBanking

* **Mã môn học:** CS504070 - Kiến Trúc Hướng Dịch Vụ
* **Học kỳ:** Fall, 2026 (HK1/2026-2027)
* **Trường:** Đại học Tôn Đức Thắng - Khoa Công nghệ Thông tin
* **Website:** https://soa.duonghuuphuc.com

---

## PHẦN 1: NỘI DUNG ĐỀ BÀI

Anh (chị) hiện thực ứng dụng mô phỏng **phân hệ đóng học phí của ứng dụng iBanking**. Hệ thống cho phép người dùng sử dụng số dư trong tài khoản để thanh toán toàn bộ khoản học phí của một sinh viên TDTU. Một người dùng có thể thanh toán học phí cho chính mình hoặc cho sinh viên khác.

### 1. Đăng nhập và thông tin người dùng
Người dùng đăng nhập vào hệ thống bằng **username và password**. Không yêu cầu hiện thực chức năng đăng ký tài khoản mới.

Hệ thống cần quản lý tối thiểu các thông tin của người dùng:
- Họ và tên;
- Số điện thoại;
- Địa chỉ email;
- Số dư khả dụng;
- Lịch sử các giao dịch đã thực hiện.

Sau khi đăng nhập thành công, người dùng có thể truy cập chức năng **Thanh toán học phí**.

### 2. Tra cứu và thanh toán học phí
Màn hình thanh toán học phí gồm ba nhóm thông tin:

#### a. Người nộp tiền:
- Họ và tên;
- Số điện thoại;
- Địa chỉ email.

Các thông tin trên được lấy tự động từ tài khoản đang đăng nhập và người dùng không được chỉnh sửa.

#### b. Thông tin học phí:
- Mã số sinh viên (MSSV);
- Họ và tên sinh viên;
- Số tiền học phí cần thanh toán.

Sau khi người dùng nhập MSSV, hệ thống phải tự động tra cứu và hiển thị thông tin sinh viên cùng khoản học phí còn phải thanh toán. Hệ thống chỉ cho phép **thanh toán toàn bộ khoản học phí**, không thực hiện thanh toán một phần.

#### c. Thông tin thanh toán:
- Số dư khả dụng của người nộp tiền;
- Số tiền cần thanh toán;
- Các thỏa thuận và điều khoản của hệ thống.

Giao dịch chỉ được phép thực hiện khi khoản học phí tồn tại, chưa được thanh toán và số dư khả dụng của người nộp tiền **lớn hơn hoặc bằng** số tiền cần thanh toán.

Nút **Xác nhận giao dịch** chỉ khả dụng khi các thông tin cần thiết đã đầy đủ và hợp lệ.

### 3. Xác thực giao dịch bằng OTP
Sau khi người dùng xác nhận giao dịch, hệ thống gửi một **mã OTP qua email** đến địa chỉ email của người nộp tiền.

Mỗi OTP phải:
- Được gắn với một giao dịch cụ thể;
- Không trùng với OTP đang có hiệu lực của giao dịch khác;
- Có thời hạn hiệu lực tối đa **5 phút**;
- Chỉ được sử dụng thành công một lần.

Người dùng nhập OTP và thực hiện xác nhận lần cuối. Hệ thống chỉ tiếp tục xử lý giao dịch khi OTP hợp lệ và còn thời hạn.

### 4. Xử lý giao dịch thành công
Sau khi OTP được xác thực, hệ thống phải thực hiện đầy đủ các thao tác:
- Kiểm tra lại tính hợp lệ của giao dịch và số dư khả dụng;
- Trừ số tiền tương ứng khỏi tài khoản người nộp tiền;
- Cập nhật khoản học phí tương ứng thành **đã thanh toán**;
- Lưu giao dịch vào lịch sử giao dịch của người dùng;
- Gửi email xác nhận giao dịch thành công đến người nộp tiền;
- Kết thúc giao dịch và hiển thị kết quả cho người dùng.

### 5. Tính nhất quán của giao dịch
Do hệ thống liên quan đến giao dịch tài chính, việc xử lý phải đảm bảo **tính nhất quán của dữ liệu (data consistency)**.

Hệ thống phải xử lý đúng ít nhất hai tình huống có thể xảy ra đồng thời:
- **Nhiều giao dịch trên cùng một tài khoản:** khi một giao dịch đang thực hiện thanh toán, hệ thống phải ngăn việc các giao dịch đồng thời sử dụng cùng một số dư dẫn đến chi tiêu vượt quá số dư khả dụng.
- **Nhiều tài khoản thanh toán cùng một khoản học phí:** nếu hai người dùng đồng thời thanh toán cho cùng một MSSV, hệ thống phải đảm bảo khoản học phí chỉ được thanh toán thành công **một lần**.

Sau khi giao dịch hoàn tất, số dư tài khoản, trạng thái học phí và lịch sử giao dịch phải phản ánh đúng kết quả cuối cùng.

### Yêu cầu:
Dựa vào mô tả trên, anh (chị) tiến hành **phân tích, thiết kế và hiện thực phân hệ đóng học phí**, đáp ứng các yêu cầu sau:
1. **Phân tích nghiệp vụ và dữ liệu** của phân hệ; mô tả kết quả phân tích bằng các lược đồ phù hợp, tối thiểu gồm **Use Case Diagram** và **Entity Relationship Diagram (ERD)**.
2. **Thiết kế kiến trúc Microservices** cho phân hệ; xác định các service, trách nhiệm của từng service và cách thức giao tiếp giữa các service. Trình bày thiết kế bằng **Microservices Architecture Diagram**.
3. **Thiết kế REST API** cho các chức năng của phân hệ; xác định URI, HTTP Method, Input/Request, Output/Response và HTTP Status Code của các API.
4. **Thiết kế và hiện thực cơ sở dữ liệu** của phân hệ bằng SQL và/hoặc NoSQL phù hợp.
5. **Lập trình các service và API** để hiện thực đầy đủ luồng nghiệp vụ được mô tả.
6. **Hiện thực cơ chế xử lý transaction và concurrency**, đảm bảo tính nhất quán của dữ liệu trong các tình huống giao dịch đồng thời được mô tả.
7. **Lập trình giao diện tương tác người dùng**, ưu tiên Web Application, và tích hợp với các API đã xây dựng.
8. **Chuẩn bị tài liệu và trình diễn sản phẩm**, bao gồm hướng dẫn cài đặt, khởi chạy và sử dụng hệ thống.

---

## PHẦN 2: PHIẾU CHẤM ĐIỂM & TIÊU CHÍ ĐÁNH GIÁ

### I. Thông tin sinh viên
- **Họ và tên SV1:** ................................................................ **MSSV:** ................................. **Mã nhóm BC:** ........................
- **Họ và tên SV2:** ................................................................ **MSSV:** ................................. **Mã nhóm BC:** ........................
- **Họ và tên SV3:** ................................................................ **MSSV:** ................................. **Mã nhóm BC:** ........................

### II. Tiêu chí đánh giá

| Tiêu chí | Yêu cầu đánh giá | Điểm | Ghi chú |
| :--- | :--- | :---: | :--- |
| **1. Phân tích nghiệp vụ & UML** | - 0.5: Use Case Diagram mô tả đúng các actor và chức năng chính.<br>- 0.5: ERD xác định hợp lý các entity, thuộc tính, khóa và quan hệ phục vụ nghiệp vụ. | .... / 1.0 | |
| **2. Kiến trúc Microservices** | - 0.5: Có Microservices Architecture Diagram rõ ràng.<br>- 0.5: Phân rã các service hợp lý, xác định được trách nhiệm của từng service.<br>- 0.5: Thể hiện được giao tiếp giữa các service, database/data store và external service; giải thích được lựa chọn kiến trúc. | .... / 1.5 | |
| **3. Thiết kế REST API** | - 0.5: Xác định đầy đủ API cần thiết cho các chức năng chính; URI và HTTP Method hợp lý.<br>- 0.5: Có Request/Response model, HTTP Status Code, validation và error handling phù hợp. | .... / 1.0 | |
| **4. Database & Data Persistence** | - 0.5: Database được hiện thực phù hợp với thiết kế và lưu trữ đầy đủ dữ liệu cần thiết.<br>- 0.5: Có constraints/data validation cần thiết, dữ liệu mẫu và persistence hoạt động đúng. | .... / 1.0 | |
| **5. Hiện thực chức năng & Payment Workflow** | - 0.5: Đăng nhập, thông tin tài khoản và tra cứu học phí hoạt động.<br>- 0.5: Khởi tạo và thực hiện được giao dịch thanh toán, kiểm tra số dư và trạng thái học phí.<br>- 0.5: OTP được sinh, gắn với giao dịch, có thời hạn, sử dụng một lần và gửi qua email.<br>- 0.5: Thanh toán thành công cập nhật số dư, gạch nợ học phí, lưu lịch sử giao dịch và gửi email xác nhận. | .... / 2.0 | |
| **6. Transaction & Concurrency** | - 0.5: Giao dịch đảm bảo tính nhất quán khi cập nhật các dữ liệu liên quan.<br>- 0.5: Xử lý đúng nhiều giao dịch đồng thời trên cùng một tài khoản, không để chi tiêu vượt số dư.<br>- 0.5: Xử lý đúng nhiều tài khoản cùng thanh toán một khoản học phí, đảm bảo khoản học phí chỉ được thanh toán thành công một lần. | .... / 1.5 | |
| **7. User Interface & Integration** | - Giao diện hỗ trợ được toàn bộ luồng chính: đăng nhập $\rightarrow$ tra cứu học phí $\rightarrow$ thanh toán $\rightarrow$ OTP $\rightarrow$ kết quả/lịch sử và thực sự tích hợp với backend API. | .... / 0.5 | |
| **8. Documentation, Deployment & Demonstration** | - 0.5: Có README/tài liệu hướng dẫn cài đặt, cấu hình và khởi chạy.<br>- 0.5: Các thành phần của hệ thống có thể được triển khai và tích hợp để chạy hoàn chỉnh; khuyến khích Docker/Docker Compose.<br>- 0.5: Demo thành công các chức năng chính và giải thích được kiến trúc, API, transaction/concurrency đã hiện thực. | .... / 1.5 | |
| **TỔNG ĐIỂM** | | **.... / 10** | |

---

### III. Mức điểm mục tiêu
*(Sinh viên không in và nộp kèm trang này khi báo cáo)*

| Mức điểm | Mức độ hoàn thành kỳ vọng |
| :---: | :--- |
| $< 5.0$ | Sản phẩm chưa hoàn chỉnh; thiếu nhiều chức năng chính hoặc không thể chạy/demo được đầy đủ. |
| $5.0 - 5.9$ | Có sản phẩm chạy được ở mức cơ bản; có database, API và UI; thực hiện được một phần workflow chính nhưng kiến trúc Microservices, OTP, transaction/concurrency còn thiếu hoặc chưa hoàn chỉnh. |
| $6.0 - 6.9$ | Hoàn thành phần lớn chức năng nghiệp vụ; REST API và database hoạt động; có kiến trúc Microservices; thực hiện được payment workflow cơ bản nhưng một số yêu cầu nâng cao như OTP/email hoặc concurrency chưa hoàn chỉnh. |
| $7.0 - 7.9$ | Hoàn thành đầy đủ nghiệp vụ chính: đăng nhập, tra cứu học phí, thanh toán, OTP/email, cập nhật dữ liệu và lịch sử giao dịch. Các service được phân rã và giao tiếp được với nhau. Có validation và error handling. |
| $8.0 - 8.9$ | Đáp ứng đầy đủ mức 7; kiến trúc Microservices được hiện thực đúng, REST API được thiết kế tốt; transaction đảm bảo consistency; xử lý và demo thành công cả hai tình huống concurrency của đề bài. |
| $9.0 - 9.5$ | Đáp ứng đầy đủ mức 8; kiến trúc và code có chất lượng tốt; service/data ownership rõ ràng; API documentation; automated testing; deployment thuận tiện (ví dụ Docker/Docker Compose); giải thích tốt các quyết định thiết kế. |
| $10.0$ | Sản phẩm hoàn chỉnh và có engineering quality nổi bật: kiến trúc, implementation, testing và deployment nhất quán; có các giải pháp nâng cao phù hợp như integration/E2E test, concurrency test, idempotency, API Gateway, logging/tracing; demo và bảo vệ thiết kế xuất sắc. |

### IV. Điều kiện giới hạn điểm

| Trường hợp | Điểm tối đa |
| :--- | :---: |
| Không có sản phẩm có thể khởi chạy và demo | $4.0$ |
| Chỉ hiện thực dưới dạng Monolithic Application, không có các service/microservice thực sự giao tiếp với nhau | $6.5$ |
| Không hiện thực quy trình xác thực OTP | $7.0$ |
| Không có giải pháp xử lý Transaction/Concurrency | $7.5$ |
| Không có Microservices Architecture Diagram | $8.0$ |