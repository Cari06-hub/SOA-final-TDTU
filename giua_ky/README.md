# Tài liệu giai đoạn GIỮA KỲ

Thư mục này gom **toàn bộ tài liệu của bài giữa kỳ**. Báo cáo giữa kỳ mô tả mã nguồn ở thời điểm giữa kỳ (lúc hệ thống còn đang làm dở), **không phải** mã nguồn final ở gốc repo.

- Mã nguồn giữa kỳ vẫn còn trong lịch sử git, ở commit `9fc960a`. Muốn xem lại thì chạy: `git worktree add ../gk-code 9fc960a`.
- Mã nguồn final nằm ở gốc repo, xem [README chính](../README.md) và [docs/THIET_KE.md](../docs/THIET_KE.md).

| Đường dẫn | Nội dung |
|---|---|
| `BaoCao_GiuaKy_SOA_hoan_chinh.docx` | Báo cáo giữa kỳ theo mẫu khoa (trang bìa, lời cảm ơn, cam đoan, tóm tắt để nhóm tự điền) |
| `BAO_CAO_GIUA_KY_SOA.md` | Bản nháp báo cáo giữa kỳ dạng Markdown (cũ) |
| `tai_lieu_on_tap_van_dap.md` | Tài liệu ôn vấn đáp, viết theo code giữa kỳ |
| `drawio/*.drawio` | Mã nguồn các sơ đồ trong báo cáo. Mở bằng https://app.diagrams.net (File → Open from → Device) rồi Export PNG |
| `sql/schema.sql` | Script DDL ở Mục 3.3 (4 database + dữ liệu mẫu) |
| `tests/concurrency_test.py` | Script kiểm thử concurrency ở Mục 5.3 |
| `docker/` | Dockerfile + docker-compose.yml ở Mục 5.2 |

`sql/`, `tests/` và `docker/` viết cho **cấu trúc code giữa kỳ** (commit `9fc960a`), không chạy được với code final. Code final đã có `docker-compose.yml`, `db/init/` và `tests/` riêng ở gốc repo.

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
| 5.2 | Chụp terminal khi chạy `python giua_ky/tests/concurrency_test.py` |
| 5.3 – 5.7 | Chụp màn hình giao diện: đăng nhập, tra cứu & thanh toán, nhập OTP, email OTP/biên lai, lịch sử giao dịch |

Chèn hình xong, trong Word nhấn `Ctrl + A` rồi `F9` (chọn "Update entire table") để cập nhật Mục lục, Danh mục hình vẽ và Danh mục bảng biểu.
