# Thư mục báo cáo giữa kỳ

| Đường dẫn | Nội dung |
|---|---|
| `BaoCao_GiuaKy_SOA_hoan_chinh.docx` | Báo cáo đã hoàn thiện (trang bìa, lời cảm ơn, cam đoan, tóm tắt giữ nguyên để nhóm tự điền) |
| `drawio/*.drawio` | Mã nguồn các sơ đồ mới - mở bằng https://app.diagrams.net (File → Open from → Device) rồi Export PNG |
| `sql/schema.sql` | Script DDL Mục 3.3 (4 database + dữ liệu mẫu) |
| `tests/concurrency_test.py` | Script kiểm thử concurrency Mục 5.3 |
| `docker/` | Dockerfile + docker-compose.yml Mục 5.2 |

## Các vị trí cần chèn hình (khung vàng nét đứt trong file Word)

| Hình | Nguồn |
|---|---|
| 3.1 | `drawio/hinh_3_1_xac_thuc_jwt.drawio` |
| 4.1 | `drawio/hinh_4_1_sequence_thanh_toan.drawio` |
| 4.2 | `drawio/hinh_4_2_may_trang_thai.drawio` |
| 4.3 | `drawio/hinh_4_3_saga_orchestration.drawio` |
| 4.4 | `drawio/hinh_4_4_concurrency_so_du.drawio` |
| 4.5 | `drawio/hinh_4_5_concurrency_hoc_phi.drawio` |
| 5.1 | `drawio/hinh_5_1_trien_khai_docker.drawio` |
| 5.2 | Chụp terminal khi chạy `python report/tests/concurrency_test.py` |
| 5.3 – 5.7 | Chụp màn hình giao diện: đăng nhập, tra cứu & thanh toán, nhập OTP, email OTP/biên lai, lịch sử giao dịch |

Sau khi chèn hình: trong Word nhấn `Ctrl + A` rồi `F9` (chọn "Update entire table") để cập nhật lại Mục lục, Danh mục hình vẽ và Danh mục bảng biểu.
