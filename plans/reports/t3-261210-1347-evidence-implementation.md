# T3 — Triển khai execution evidence

Owner duyệt wireframe `9807264`. UI đọc `timeline` từ contract T1 commit `2050e36`, dùng `parent_id` thực, trạng thái và duration được ghi; hiển thị retrieval IDs, selected IDs, loại graph relationship, verdict, correction và attempt khi có. Timeline cuộn độc lập, chi tiết mở rộng, không render provenance thô. Answer lấy từ response T1; nếu response cũ chứa JSON preview thì hiển thị thông báo unavailable. Không sửa bảng kết quả, pagination, View all, login hay admin. Usage summary và Time breakdown giữ cách hiển thị và tính toán tại integration `e9b12b8`.

## Kiểm chứng

Chrome headless với API giả lập: Baseline ngắn và Proposed dài, graph IDs/relations, parent ID, timeline cuộn, pagination, modal, mobile, duration, giá nhỏ, giá trị thiếu và iframe co theo nội dung đạt. `tests/product/t3/test_ui_routes.py`: 5 đạt, một cảnh báo TestClient. Kiểm thử không dùng evidence production. Nội dung knowledge và per-attempt usage thực tế phụ thuộc contract cuối T1; commit T1 hiện `2050e36` trả usage rỗng và chưa cung cấp nội dung knowledge public. UI báo unavailable thay vì tạo dữ liệu.

## Bàn giao T0

Contract T1 có thay đổi đang hoàn thiện chưa commit. T0 cần tích hợp T1, đối chiếu schema cuối và kiểm thử lại bằng evidence runtime được phép trước khi phát hành. Phần UI hiện chưa kết nối catalog knowledge mới chưa hoàn thiện; cần mở rộng renderer sau khi schema cuối được công bố. Nhánh T3 phân kỳ integration ở phần attempt cost; khi cherry-pick cần giữ thay đổi cost đã tích hợp. Không tự triển khai.
