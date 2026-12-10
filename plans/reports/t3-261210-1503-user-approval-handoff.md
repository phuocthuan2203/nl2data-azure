# T3 — Bàn giao giao diện phê duyệt user

Base `c8fc6f1`, branch `product/t3-approval`. Users hiển thị Pending approval/Approved và nút Approve hoặc Revoke access cho user thường; thao tác PATCH status và tải lại danh sách. Pending dùng thông báo owner yêu cầu, khóa submit, giữ danh sách phiên; `/api/me` được kiểm tra khi phiên hiển thị lại, trước submit và định kỳ trong khi chờ. Các UI UX-01–14 không thay đổi.

## Contract T1 và giới hạn cần xử lý

Tại thời điểm bàn giao, worktree T1 `/tmp/nl2data-product-t1` đang có thay đổi chưa commit: `status` là `PENDING`/`ACTIVE`/`DISABLED`/`REMOVED`, PATCH admin chuyển PENDING → ACTIVE để duyệt và ACTIVE → PENDING để thu hồi. Kiểm thử T1 đang viết xác nhận revoke về PENDING. Contract nháp `docs/t1-user-approval-contract.md` xác nhận các chuyển trạng thái này; thay đổi T1 vẫn chưa commit. Cần T0 tích hợp commit T1 cuối và đối chiếu lại contract trước release.

Bản backend T1 hiện tại cho pending xem danh sách history, nhưng `present_view` xóa `response`, còn result yêu cầu `require_approved`; evidence đã lọc vẫn truy cập được. Vì vậy pending không thể xem answer hoặc result cũ; điều này có thể không đáp ứng yêu cầu owner “Allow access to existing authorized session history” nếu yêu cầu gồm nội dung phiên. Cần T0/T1 giải quyết boundary này trước nghiệm thu, không bypass kiểm soát backend trong UI. Fixture Chrome đã phản ánh việc answer bị ẩn; chưa chứng minh xem được nội dung history cũ.

## Kiểm chứng

Chrome headless dùng API giả lập theo contract T1 đang phát triển: pending và khóa submit; history danh sách; admin approve, refresh; user active; admin revoke về pending; đổi trạng thái trong phiên đang mở: đạt. Kiểm thử Chrome hồi quy trace, history, pagination và View all đạt. `tests/product/t3/test_ui_routes.py`: 5 đạt; một cảnh báo TestClient. Node syntax, Ruff và `git diff --check` đạt. Chưa kiểm browser với backend T1/PostgreSQL tích hợp hoặc xác thực thật; không deploy.
