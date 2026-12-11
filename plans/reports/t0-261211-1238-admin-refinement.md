# T0 — Admin Usage và Users

- Trước thay đổi, develop và origin/develop cùng `2da722b156f41599fe067dfc371026fbc1330903`; production revision `nl2data-product--adminoverview2da722b` Healthy, RunningAtMaxScale, 100% traffic. Chưa kiểm tra admission trực tiếp trong phiên này.
- Nguyên nhân: `summarize_usage` đặt tổng bằng null khi trường tương ứng thiếu; cached token embedding không áp dụng nhưng vẫn khiến cached total thiếu. `_measurement` còn xóa mọi tổng nếu run chưa terminal hoặc thiếu model span; `overview` tiếp tục trả null nếu bất kỳ run nào thiếu tổng. Report trước xác nhận chat có input/output và embedding có input thực tế; không có lý do sửa bản ghi cũ.
- Thay đổi đang nằm trong working tree: cộng từng attempt đã ghi theo kỳ lọc có sẵn, đánh dấu completeness theo từng trường, không cộng lại cached input, bỏ output embedding không áp dụng; rút gọn cost card và căn năm cột Users. Chưa thay đổi công thức chi phí, schema hay dữ liệu production.
- Kiểm thử: 2 unit passed, 2 integration skipped vì chưa cấu hình PostgreSQL disposable; Ruff, Node syntax và diff check đạt. Chrome fixture kiểm tra tổng, nhãn partial, loại bỏ chi tiết giá, căn lề và nút theo vai trò đạt. Chrome fixture Overview trước đó đạt. Lần chạy thêm `test_ui_routes.py` bị treo và đã dừng; không tính là pass.
- Còn thiếu: kiểm thử PostgreSQL/API cho lọc kỳ, các trạng thái measurement, cost và authorization; kiểm thử tương tác role thực tế và xác minh cutover có admission đóng, không execution segment đang chạy, giữ queue/WAITING. Cần rà soát chính xác completeness của bản sửa trước khi release. Chưa commit, push hoặc triển khai; không chạy inference, không đổi Azure hay database. Remote develop và main được đối chiếu trực tiếp, lần lượt tại `2da722b` và `27630ef`.

## Kiểm chứng tiếp tục trước rollout

- PostgreSQL disposable `admin_http_test`: 3 kiểm thử tập trung đạt, gồm tổng chat/embedding và retry, partial/unavailable, lọc start, từ chối USER và cost fixture không đổi. Hai lần đầu thất bại do fixture ghi vào run terminal và sai tên ORM; đã sửa fixture và chạy lại trên database thử nghiệm sạch. Archive backup rỗng và trước reset được kiểm danh mục; lần kiểm archive đầu dùng thiếu stdin, đã kiểm lại thành công.
- Trước cutover, migration production và code cùng `0090_session_soft_delete`; admission đang bật, không có PROCESSING hoặc QUEUED, có một WAITING. Chỉ đọc số lượng trạng thái, không export dữ liệu production.
- Worker khóa hàng settings trước khi chuyển QUEUED sang PROCESSING; đóng admission riêng không chặn clarification. Cutover phải giữ khóa hàng settings cho đến khi revision cũ dừng, sau đó cho phép revision mới phục hồi queue, và khôi phục admission theo giá trị ban đầu.

## Rollout và trạng thái cuối

- Image `sha256:10a68b56c0ea11851442aaca1bc5bce1aa65c516a2e4b9a71e66fe3d0ed50e1f` dựa trên image production trước đó, chứa ba file từ commit `d98c7327c395dd461e5e98598a8ec7fd688f2c3a`; checksum trong image khớp source. Không thay schema hoặc tạo backup production.
- Admission ban đầu `true` được đóng qua AdminService có audit. Giữ khóa hàng settings ngăn worker bắt đầu segment, xác nhận 0 PROCESSING, 0 QUEUED và 1 WAITING trước khi dừng revision cũ. Azure tự kích hoạt lại revision cũ khi update; đã deactivate lại, chỉ revision mới còn active.
- `nl2data-product--adminrefined98c732` Healthy, RunningAtMaxScale, 100% traffic; startup và `/healthz` 200, HTTPS `/` 200, Admin ẩn danh 401. Nhả khóa và khôi phục admission `true`; kiểm tra sau rollout vẫn có 1 WAITING, không có PROCESSING hoặc QUEUED và migration vẫn `0090_session_soft_delete`. Không chạy inference.
- Giao diện được kiểm tra bằng Chrome fixture; chưa kiểm tra trang production qua phiên Admin đã xác thực trong lượt này.
