# T4 — PostgreSQL firewall cutover

Trạng thái: cutover hoàn tất; kiểm chứng sau propagation đạt. Ngày 10/12/2026, subscription `618cba7a-69a1-4ce7-94a2-7219c7bb2111`, `rg-azure-experiment`, server `azure-experiment-pg-ea`. Ledger gốc integration checkpoint `45b8f09`; SHA-256 `43815ea7a85b0a6b18eca7c787d76bcefabf08cd54c586f1f47a2d4008a51139`.

Trước cutover, kiểm Azure xác nhận đủ 118/118 rule khớp ledger, hai rule gốc và all-Azure còn nguyên; 161 outbound IP khớp đúng tập được duyệt. Revision `nl2data-product--0000006` Healthy, 100% traffic. Hai managed identity kết nối mới thành công tới database tương ứng, read-only.

Đã xóa đúng `nl2data-product-temporary-azure-services`; Azure CLI trả thành công. Kiểm tra sau thay đổi bước đầu: 161 IP, 0 IP thiếu/thừa, 0 rule thiếu/sai/ngoài tập, rule all-Azure không còn. Kết nối mới từ replica revision `0000006` qua Product MI và Financial MI đều `SELECT 1` thành công, IP nguồn `20.196.245.96`. Revision Healthy, traffic 100%, endpoint HTTPS `/` trả 200. Sau hơn năm phút kể từ khi lệnh xóa hoàn tất, chạy lại kiểm tra: 161 IP được bao phủ chính xác; 118 rule khớp ledger, không có rule trial ngoài tập; tổng 120 rule gồm 118 rule được duyệt và hai rule gốc có địa chỉ không đổi; all-Azure vắng mặt. Cả hai managed identity tiếp tục mở kết nối PostgreSQL mới thành công và trả `SELECT 1`, nguồn `20.196.245.96`. Revision `0000006` Healthy, một replica, traffic 100%; HTTPS `/` trả 200.

Không tạo tài nguyên mới, không thay đổi admission, không xóa hai rule gốc hoặc gọi inference. Phép thử chỉ in marker, source IP và hằng số, không in token hay dữ liệu Financial. Cần T0 tiếp tục các gate độc lập trước khi mở admission, nhất là authenticated origin guard và giám sát khi outbound IP thay đổi.

## Bàn giao T0

- Đồng bộ ledger tại worktree tích hợp với kết quả Azure: 118 rule đã xác nhận, trạng thái cutover hoàn tất và rule tạm đã xóa. Ledger ở worktree T0 không được worker này sửa trực tiếp.
- Sau deployment, scale hoặc maintenance và định kỳ, chạy `python3 scripts/check_product_firewall_allowlist.py` trong worktree tích hợp; đối chiếu thay đổi outbound IP, cảnh báo và xử lý theo quyền hiện hành. Chưa có lịch giám sát tự động; IP có thể đổi giữa hai lần kiểm tra.
- Admission không được sửa trong assignment này. Chưa kiểm lại bằng phiên administrator; T0 tiếp tục quản lý gate admission, authenticated origin guard và các gate khác trong handoff.
- Nếu kết nối thất bại sau này, thực hiện rollback đã được duyệt: khôi phục rule tạm `nl2data-product-temporary-azure-services` với start/end `0.0.0.0`, kiểm kết nối mới và báo phạm vi all-Azure; không xóa hai rule gốc. Không cần rollback trong lần cutover này.
