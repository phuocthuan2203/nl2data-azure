# T3 — Bàn giao phân trang kết quả

Owner đã duyệt wireframe `2941be4`. Thay đổi áp dụng vào workspace user, dùng kết quả từ `/api/runs/{id}/result` chung cho Baseline và Proposed; không đổi backend contract. Mỗi trang có tối đa 10 dòng. Với hơn 10 dòng, View all hiển thị mọi dòng hiện có, cuộn trong modal, giữ header và khóa cuộn nền. Kết quả không đầy đủ được cảnh báo trong bảng và modal; `row_count` của contract đếm số dòng hiện có, không suy diễn tổng số dòng chưa được trả về.

## Kiểm chứng

- Chrome headless dùng workspace và API giả lập trên loopback: cả hai engine, 0, 1, 10, 11, 35 và 1.000 dòng, kết quả không đầy đủ, trang 2, Escape, nút đóng, focus, khóa cuộn nền, header sticky, overflow ngang và viewport mobile đều đạt. Đây là kiểm thử UI với response giả lập, không phải kiểm chứng backend live.
- `tests/product/t3/test_ui_routes.py`: 5 đạt; một cảnh báo deprecation của Starlette TestClient.
- `node --check` cho script UI và kiểm thử browser; `git diff --check` đạt.

## Tích hợp

T0 cherry-pick commit triển khai T3 lên nhánh tích hợp và chạy lại kiểm thử trong composition hiện hành. Revision tích hợp đã đối chiếu là `aaef4ca21f1ce5bd57a0cb4aa6252f149be77ec2`. Nhánh T3 không chứa toàn bộ các commit tích hợp gần đây; patch triển khai chỉ sửa phần kết quả và style tương ứng, không thay các thay đổi khác của T0. Không triển khai độc lập; xác minh runtime thật sau tích hợp vẫn thuộc T0.

Để chạy lại kiểm thử browser, dùng Node có `WebSocket` toàn cục, khởi động `python3 tests/product/t3/result_table_server.py`, mở Chrome headless với `--remote-debugging-port=19223 --remote-allow-origins='*'` tại `http://127.0.0.1:19321/product/user`, sau đó chạy `node tests/product/t3/result_table_browser.cjs 19223`. Server chỉ bind loopback và chỉ dùng dữ liệu giả lập.
