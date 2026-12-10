# T0 — Tích hợp evidence và session deletion

Code để T2 kiểm định: `2d04344bb5e42be8a235aabcae918359f9af2b1a`. Các commit T1 `bdb3352`, `a9c37f3`, `ac76673` và T3 `8586063`, `80b5665` được tích hợp theo dependency, không xung đột. Commit T0 bổ sung guard rollback `0090`: giữ lock trên admissions và từ chối downgrade khi còn marker; không tự xóa hay khôi phục session. Không sửa engine Research, Usage summary hoặc Time breakdown.

Image từ code trên đã publish vào ACR hiện có: `azureexperimente72.azurecr.io/nl2data-product@sha256:a0762d16f649a5e7abb5d90c1d576d5e02ae77dd631b4a54a67fd6bc9281fb3b`. Origin ASGI synthetic offline đạt. **Chưa deploy**; cần T2 nghiệm thu độc lập commit code này, bao gồm guard rollback mới.

## Q03 production

Đọc chỉ metadata đã lọc: có hai run `COMPLETED/ANSWER` sau release, một Baseline và một Proposed. Mỗi run có SQL đã persist, selected/delivered true, result reference và response reference đều khớp; event ghi cặp candidate/result khớp tương ứng. Filter aggregate cũ loại SQL, `safe_sql` mới cho phép SQL đã lưu ở cả hai run. Đây là kiểm tra projection trên dữ liệu production đã lưu, chưa kiểm User/Admin endpoint live trên image mới; không ghi SQL hoặc identity.

## Kiểm thử

- 33 focused tests passed; PostgreSQL disposable: 2 passed gồm deletion và guard không cho downgrade có marker. Downgrade khi không có marker cũng đạt trên database disposable đã backup.
- Runner T2 hiện hành với UX-20: product/Chrome/PostgreSQL synthetic đạt; hai test admin đạt. Browser fixture pagination/history/timeline đạt. Runner T1 pin phiên bản T2 cũ báo UX-05 vì còn kỳ vọng timeline phẳng; runner T2 hiện hành đã kiểm thứ tự architecture và toàn bộ span theo contract mới. Không coi lần chạy cũ là pass. Chrome profile còn file khi cleanup lần đầu, đã dọn phần do test tạo.
- Backup product `/tmp/nl2data-product-before-soft-delete-1654.dump` đã kiểm archive và restore offline. Đây là checkpoint chuẩn bị; phải backup mới sau drain ngay trước migration production. Không chạy paid inference.

## Migration và rollback

Sau T2 PASS: giữ admission đóng trong cửa sổ release, drain run và ngăn clarification mới; backup product mới và kiểm restore, chụp inventory marker/admission/credit và schema; dừng revision cũ, apply `0090_session_soft_delete`, deploy digest đã được T2 duyệt và kiểm ownership, deletion, accounting, Admin/User evidence trước khi mở admission. Giữ Financial grants, identity, settings và các tài nguyên hiện có.

Ưu tiên rollback **binary có enforce soft deletion và giữ schema 0090**; kiểm các session đã xóa vẫn 404 cho owner, Admin evidence/accounting và admission/credit giữ nguyên. Không quay về `0000012` hoặc binary cũ không hiểu marker khi có deleted session. Nếu cần downgrade schema, dừng app và mọi writer, backup và kiểm restore, kiểm số marker; migration sẽ tự từ chối nếu còn marker. Khi số marker bằng 0, downgrade `0090 → 0080` mới được phép, xác nhận schema/ownership rồi deploy binary tương thích. Nếu còn marker mà không có image tương thích, giữ app đóng và xử lý bằng thay đổi được duyệt; không xóa marker, khôi phục phiên ẩn hoặc phục hồi backup cũ làm mất các deletion mới.

## Consolidation

Giữ nguyên owner files, worktree và các nhánh theo [inventory trước](t0-261210-1456-product-consolidation.md); T2 đang có thay đổi acceptance chưa commit, không ghi đè. Chưa push hoặc xóa. Không triển khai trước T2 PASS trên commit cuối.
