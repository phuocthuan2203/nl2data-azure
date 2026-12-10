# T3 — Bàn giao UX-15, UX-16 và UX-20

Nhánh `product/t3-admin-evidence` giữ commit renderer Admin `8586063`. T1: evidence architecture `a9c37f3`, Admin evidence `bdb3352`, soft delete `ac76673`. Contract UX-20 và ma trận QA dùng chung tại [handoff](../../docs/ux20-session-deletion-handoff.md); T2 đã được thông báo trực tiếp và xác nhận đưa vào audit.

## Thay đổi và bằng chứng

- UX-15: Chrome 1280×800 với 12 session tái hiện grid ép mỗi hàng còn khoảng 22,7 CSS px, `scrollHeight == clientHeight`, wheel không thay đổi `scrollTop`. Grid rows dùng chiều cao nội dung, nội dung dài xuống dòng; chỉ danh sách cuộn. Kiểm thử Chrome wheel thật cho 0, 1, 5, 12, 30, 100 session, viewport desktop/mobile và page scale 1,25 đạt: không cắt text, tải tiếp, tới hàng cuối, brand/footer giữ vị trí. CSS zoom 1,3 của sản phẩm được giữ.
- UX-16: renderer chung dùng `architecture.components` của T1; ghép model summary và technical spans chỉ bằng parent thực, giữ sequence/timestamp; retrieval liên quan cùng owner chỉ nhóm khi liên tiếp để không đảo thứ tự. Correction/retry có mốc riêng khi timestamp được ghi; span không có owner nằm trong mục kỹ thuật riêng. View relevant step mở các cấp ẩn và highlight event. SQL hiển thị từ candidate backend, không tạo SQL. Chrome fixture kiểm tra User/Admin, trace dài, hai engine, Planner/SQL trực tiếp, correction, failure, refusal, recovered error và navigation đạt.
- UX-20: nút xóa có xác nhận, keyboard focus và xử lý lỗi; chỉ terminal được thao tác, 204 bỏ khỏi sidebar, session đang mở trở về New question, offset tải tiếp được điều chỉnh. Chrome fixture kiểm tra cancel, lỗi, inactive/current, active/WAITING, focus, scroll, tải tiếp và reload đạt. T1 `ac76673` quy định DELETE idempotent 204, 409 cho active/WAITING, 404 cho owner khác; T2 báo test PostgreSQL độc lập trên backend này đạt 1 test. UI fixture không chứng minh isolation/accounting backend.
- Theo QA T2 `t2-261210-1633-product-ux-handoff.md`, sửa thêm header Admin Runs từ Elapsed thành User đúng dữ liệu và bỏ màu đỏ cho trạng thái thành công; Chrome fixture đã kiểm tra.

Bộ UI route: 5 đạt, một cảnh báo TestClient. Node syntax, Ruff và `git diff --check` đạt. Không sửa Usage summary, Time breakdown, Results pagination, View all, authentication, approval hoặc admin settings.

## Bàn giao T0/T2

T0 tích hợp `bdb3352`, `a9c37f3`, `ac76673` cùng các commit T3 và chạy migration `0090` theo contract T1; backup trước migration. Downgrade xóa marker khiến phiên ẩn xuất hiện lại: đánh giá và chuẩn bị restore trước rollback. T2 cần chạy lại audit Chrome với backend/ProductEvidenceModels và PostgreSQL disposable trên revision tích hợp, gồm cross-user/direct API sau xóa, Admin visibility và credits/usage/cost/lifetime không đổi.

Chrome ở đây dùng fixture synthetic. Không có kiểm chứng production hay browser zoom UI thực qua shortcut: headless không áp dụng Ctrl+plus; page scale 1,25 và CSS zoom đã được kiểm thử, cần T2 kiểm thêm browser zoom thực trong audit. Không deploy.
