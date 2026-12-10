# T3 — sao chép và nối wireframe gốc

Ba template được sao chép nguyên byte từ `018d3e066eb169fbf7a504e95f30176dd33561b9`. Trước tích hợp, `cmp` xác nhận cả ba bản sao và ảnh Chrome ở 1440×900, device scale 1 sai khác 0 pixel. Sau tích hợp, toàn bộ element và attribute ngoài script của mỗi template vẫn trùng bản gốc; ba khối CSS và CSS của iframe trace trùng nguyên văn. Thay đổi trong template chỉ gồm text cho dữ liệu chưa có, thay script mock bằng script API; không sửa file tham chiếu.

## Đối chiếu sau tích hợp

Với cùng browser, viewport, trạng thái và dữ liệu được đồng bộ vào wireframe tham chiếu, Login, User, Admin Users, Runs, Usage và Settings sai khác 0 pixel. Admin Overview còn sai khác 68 pixel trên hai hàng viền (mỗi kênh chênh một mức màu); kích thước và vị trí bốn metric đo được trùng nhau. Nguyên nhân render chưa được chứng minh, vì vậy chưa đạt điều kiện trùng pixel tuyệt đối và cần owner xem xét.

Ảnh tương ứng trong `/tmp/t3-exact-copy/`: `none-same-data.png` và `none-integrated.png`, `user-same-data.png` và `user-integrated.png`, `admin-{overview,users,runs,usage,settings}-same-data.png` và `admin-{overview,users,runs,usage,settings}-integrated.png`. Bảy ảnh trước tích hợp `*-reference.png` và `*-copy.png` cũng ở thư mục này.

## Backend và giới hạn

- Admin `/api/admin/runs` không trả question hay display name, nên giữ ô gốc và hiển thị `Unavailable`; user ID và outcome là dữ liệu backend. `/api/admin/users` không trả display name; không giả lập tên. Search run theo question chưa được backend hỗ trợ.
- Usage aggregate không trả token tách riêng chat/embedding, không trả giá theo từng attempt trong cost response, và API user không trả credit activity; giữ các ô gốc ở trạng thái unavailable. Reason trong quota dialog bị disable vì PATCH user không nhận field này. Configuration source không có trong settings response.
- Wireframe gốc chỉ có Settings read-only, không có điều khiển edit; UI này giữ read-only dù backend hỗ trợ PATCH. Wireframe không có control phân trang result hoặc lọc role; kết quả trả về được hiển thị trong bảng gốc, lịch sử và danh sách admin tự tải các trang API. Thêm các control cần owner phê duyệt vì sẽ thay cấu trúc được duyệt. Nếu backend bật hơn hai engine, hai radio gốc không đủ để chọn tất cả.
- Login giữ dropdown gốc nhưng không dùng nó để quyết định role; role được xác thực bởi backend. Các giá trị synthetic của ví dụ và mock được thay bằng dữ liệu thực hoặc unavailable. Trace giữ iframe và CSS gốc; nội dung span, SQL, usage và cost lấy từ API.

## Kiểm thử

Browser synthetic: submission trừ một credit, clarification không trừ thêm, bảng kết quả, iframe trace; năm màn hình admin, xem run, cộng/trừ credit và đổi role rồi đổi lại. Test này xác nhận bảng kết quả, không xác nhận pagination control. Pytest: 18 passed, 1 skipped (PostgreSQL T4 riêng), một warning deprecation TestClient. Ruff, Node syntax và `git diff --check` đạt. Chưa chạy lại đầy đủ browser acceptance, live Google Easy Auth hoặc xác minh CSRF/ingress; các phần shared thuộc T0.
