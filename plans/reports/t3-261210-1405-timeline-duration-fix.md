# T3 — Sửa thứ tự timeline và duration

Báo cáo T2 xác nhận renderer lồng mọi span con dưới cha làm thay đổi thứ tự đọc: workflow → SQL → Interpreter dù API ghi Interpreter trước SQL. Đã tái hiện bằng dữ liệu có parent SQL trỏ workflow. Renderer hiện giữ nguyên thứ tự chronological/sequence do API cung cấp, hiển thị số sequence và quan hệ parent đã ghi trên mỗi dòng, kèm thời điểm bắt đầu/kết thúc trong chi tiết để phân biệt span chồng lấp. Parent thiếu được báo unavailable; không suy đoán quan hệ.

Duration trong timeline và model usage dùng chung formatter: hai chữ số thập phân cho ms/s thông thường, thêm chữ số có nghĩa khi cần để số khác 0 không bị làm tròn về 0. Các đường cost trong hai khu vực tiếp tục dùng decimal formatter, không dùng scientific notation. Không thay Usage summary hoặc Time breakdown.

Chrome headless với API giả lập: cả hai engine, thứ tự Interpreter trước SQL với SQL là con workflow, parent và sequence, hai giá trị T2, số rất nhỏ, cost nhỏ, pagination, View all, scroll và mobile đạt. `tests/product/t3/test_ui_routes.py`: 5 đạt; Ruff và `git diff --check` đạt. Đây là kiểm thử UI giả lập; T0 cần chạy lại trên evidence persistence tích hợp và không suy ra kết quả production.
