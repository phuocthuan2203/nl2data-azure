# T1 — Bàn giao cấu hình user và giới hạn

## T0: cấu hình và migration

Sau khi tích hợp, cấu hình deployment `NL2DATA_AUTO_APPROVED_GOOGLE_EMAIL=tranthienthanh@qnu.edu.vn`. Giá trị không nằm trong application source. Chỉ identity Google có email_verified và email khớp chính xác mới được tạo USER/ACTIVE; identity khác vẫn USER/PENDING. Áp dụng cấu hình khi tạo account lần đầu; account đã tồn tại không đổi status, role hoặc credits qua login. Nếu giảng viên đã có account PENDING, ADMIN cần duyệt qua endpoint hiện có. DISABLED hoặc REMOVED không được login lại để tự khôi phục. Bootstrap ADMIN vẫn độc lập và chỉ chạy một lần.

Backup product database trước migration `0080_concurrent_run_limit`, nối sau `0070_user_approval`; default 5 giữ hành vi cũ. Không thay đổi Azure hay production trong assignment này. Chạy migration và deploy theo quy trình T0; image cũ không cần cấu hình limit mới, nhưng các thay đổi limit chỉ được enforcement bởi runtime mới. Research runtime không dùng cấu hình Product.

`GET/PATCH /api/admin/settings` thêm `concurrent_run_limit` integer 1–5; 5 là số worker hiện có. Cấu hình ghi database và áp dụng chung cho Baseline và Proposed mà không rebuild/restart. Giảm limit không hủy run đang xử lý, chỉ trì hoãn run tiếp theo cho đến khi số đang xử lý thấp hơn limit mới. `initial_credits` chỉ áp dụng account tạo sau khi đổi, không ghi lại balance; `admission_limit` là lifetime toàn hệ thống và chỉ được tăng theo contract hiện tại. Product dùng singleton manager với advisory lease; không giả định active-active nhiều manager.

## T3: thay đổi UI tối thiểu

Frontend `admin-wireframe.js` hiện ánh xạ lựa chọn Suspended sang backend `DISABLED`, nhưng label danh sách vẫn hiện `DISABLED`, và `options[0].disabled` ngăn bật lại tài khoản DISABLED. Giữ một status backend duy nhất; hiển thị `DISABLED` là Suspended và cho ADMIN chọn Active để gửi `PATCH /api/admin/users/{id}` với `{"status":"ACTIVE"}`. Không cho khôi phục REMOVED. Bổ sung input số 1–5 cho `concurrent_run_limit` trong Settings, đọc/ghi cùng endpoint settings; không tự tính giới hạn khác backend. Không sửa Usage summary hoặc Time breakdown.

PENDING vẫn chỉ xem workspace/history, không truy cập kết quả hoặc evidence cũ, không gửi query/clarification. DISABLED bị từ chối trên API kể cả principal cũ; ADMIN có thể reactivation qua status ACTIVE. Status persisted và admission/clarification được kiểm tra lại phía server; credits và history không bị xóa. Run đã khởi chạy trước khi suspend không bị hủy, và kết quả/evidence bị chặn trong thời gian suspended.

Kiểm thử disposable đã kiểm tra login mới và lặp lại, email khớp chính xác, verified identity, suspend/relogin, stale principal/direct API, approve/reactivate, credit mới và balance cũ, lifetime quota cạnh tranh giữa hai engine, và thay limit runtime từ 1 lên 2. Runner T2 dùng hai engine thật với transport synthetic, PostgreSQL và Chrome; không có inference trả phí.
