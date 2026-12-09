# T0 — tích hợp hệ thống sau R3

Base `116c2cf17fe14a9b3f66e047a8ca0dbf5c3fa9c7`, branch `post-r3/T0`. Chỉ dùng fixture, không gọi provider hay truy cập evaluator hoặc application database.

## Kết quả và thay đổi

- F01: Profile `evaluation` v2 cấu hình 120 giây mỗi processing segment cho cả hai engine; WAITING và queue được đo riêng qua transition. Fixture deadline rút ngắn cho cả hai engine hoàn tất hoặc kết thúc lỗi, span được đóng trong những lần thử đó. Tái hiện engine nuốt cancellation và trả thành công sau deadline; RunManager nay từ chối kết quả trễ. Tái hiện ghi candidate sau terminal; `save_result` khóa run trước khi ghi và từ chối trạng thái terminal.
- F03: Tái hiện cancellation trong model request tạo span lỗi nhưng không có bản ghi attempt. Adapter nay ghi attempt `unknown`, không suy kết quả provider, token hoặc chi phí, rồi truyền cancellation. Summary giữ tổng không biết là null; retry model được tính theo span model, Search retry được ghi riêng trong event. Không thêm giá. Chi phí ước tính không phải hóa đơn thực tế.
- F10: Kiểm tra cấu hình profile, timeout và runtime fingerprint có sẵn; source/schema/prompt, routing, index và settings được đưa vào profile snapshot. Chưa xác minh các trường qua HTTP tại cả WAITING lẫn terminal với database cô lập.

## Kiểm thử

Ba lỗi trên được tái hiện bằng fixture trước khi sửa. Kiểm thử offline với virtualenv dùng chung và `PYTHONPATH` trỏ worktree: 156 đạt, 31 bỏ qua; Ruff trên các file thay đổi đạt; `git diff --check` đạt. Các test PostgreSQL và HTTP dùng PostgreSQL bị bỏ qua vì không cấu hình test database cô lập; chỉ có PostgreSQL client, không có server `initdb`/`pg_ctl`. Không dùng database đang chạy thay thế.

## Giới hạn và phụ thuộc tích hợp

- Deadline vẫn phụ thuộc coroutine hợp tác: code nuốt cancellation vô hạn hoặc persistence bị treo có thể trì hoãn terminalization. Search đồng bộ đã bắt đầu có thể tiếp tục đến transport timeout. Cần kiểm thử tích hợp cancellation, timeout và span với các nhánh T1–T4 và database cô lập; chưa chứng minh không còn mọi span `running`.
- Guard candidate không bao phủ mọi ghi evidence hoặc API persistence tổng quát sau terminal. Các tác vụ nền không hợp tác có thể còn ghi evidence; cần kiểm thử và xử lý tại ranh giới transaction trước khi khẳng định bất biến toàn cục. Guard khóa run cần kiểm chứng race thực tế trên PostgreSQL.
- Khi ghi usage thất bại hoặc process chết, attempt vẫn có thể thiếu; attempt unknown không chứng minh provider đã nhận request hay tính phí. Dữ liệu lịch sử thiếu giá/usage không được hồi tố suy đoán.
- API tạo run và clarification không có idempotency key; nếu mất response khi tạo run và client không biết run ID, public API hiện không có cách đối soát chắc chắn. Không tự replay; evaluator độc lập sở hữu safeguard. Test lost-response thực tế qua HTTP/database chưa chạy.
- Runtime fingerprint chỉ chứng minh cấu hình snapshot từ process đang chạy; chưa restart hay xác minh runtime đang triển khai. Tích hợp cần chạy lại fingerprint và public lifecycle cả hai engine sau khi hợp nhất nhánh, với inputs tự tạo và quyền phù hợp.
