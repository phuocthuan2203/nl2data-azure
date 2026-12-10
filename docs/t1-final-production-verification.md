# Kiểm chứng production sau Financial provisioning

Ngày 10/12/2026; integration checkpoint `45b8f09462526bf36d5db65e66a36af68aa2b557`; revision `nl2data-product--0000006` Healthy, 100% traffic, replica `nl2data-product--0000006-5cdf6d66cc-v5k2m`. Các diagnostic là lệnh one-shot read-only thực thi từ replica qua Azure CLI, token lấy bằng managed identity tương ứng; không in token, dữ liệu raw hoặc giá trị aggregate. Không sửa firewall, data, grant hoặc cấu hình; không dùng inference. Search và graph không chạy lại theo yêu cầu.

| Gate | Kết quả | Bằng chứng |
|---|---|---|
| Financial MI đọc aggregate | PASS | Kết nối `nl2data-financial-mi` vào `financial` bằng token MI thực; SELECT trả một hàng trên mỗi asset `public_financial.accounts`, `customers`, `transactions`, `loans`. Không in giá trị. |
| Financial MI không đọc raw | PASS | Kiểm tra quyền SELECT bảng và cột của cả tám bảng raw `public`: 8 bảng, 0 bảng có quyền. `SELECT 1 FROM public.account WHERE false` bị PostgreSQL từ chối `InsufficientPrivilege`. Không có CREATE schema public hoặc TEMP database. |
| Cách ly hai database | PASS | Product MI kết nối product DB; Financial MI kết nối Financial DB. Product MI thử kết nối `financial` và Financial MI thử kết nối `nl2data_product`: cả hai bị PostgreSQL từ chối vì thiếu CONNECT. |
| Origin guard với phiên đã xác thực | BLOCKED | Không có session test xác thực được ủy quyền cho agent và không có diagnostic hẹp được triển khai; kiểm tra 401 ẩn danh trước đó không chứng minh origin guard sau authentication. Không giả mạo principal, lấy cookie owner hay bypass Easy Auth. T0 cần phối hợp diagnostic chỉ đọc/không thay đổi state và một session test hợp lệ theo cơ chế phê duyệt hiện hành. |
| Settings và pricing | PASS | Product MI thật đọc settings `initial_credits=30`, engines baseline/proposed, `admission_limit=300`, `admission_enabled=false`; có hai version chat và embedding thuộc `azure-global-standard-20261209-v1`. Kiểm chứng sự hiện diện/cấu hình lưu trữ, không đối chiếu giá với hóa đơn hoặc chạy inference. |

Azure CLI `containerapp exec` cần PTY; lần đầu không PTY trả lỗi ioctl, thử Python có dấu quote và SQL chưa chuẩn hóa gặp SyntaxError. Đã sửa lệnh one-shot và kiểm tra lại thành công; kết quả cluster báo success ngay cả khi Python báo exception, nên đánh giá theo output PostgreSQL thực tế chứ không theo exit code CLI. Các phép thử cross-database và raw chủ động tạo lỗi permission denied như kỳ vọng.

Không coi toàn bộ release đã sẵn sàng: authenticated origin guard còn BLOCKED và T4 xử lý firewall độc lập. Không thay đổi hoặc đánh giá trạng thái firewall trong lần kiểm chứng này.
