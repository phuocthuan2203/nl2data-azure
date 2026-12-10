# UX-20 — Handoff chung T1, T2 và T3

Owner yêu cầu xóa mềm phiên từ Recent sessions. T1 sở hữu contract, enforcement và persistence; T3 sở hữu UI; T2 thêm UX-20 vào Product QA. Không deploy và không xóa evidence hay hoàn credits.

## Contract T1 đã công bố

- `DELETE /api/runs/{run_id}` chỉ cho owner đã xác thực và đủ quyền. Trả 204 sau soft delete và khi lặp lại; 404 cho run không tồn tại hoặc không thuộc owner; 409 cho QUEUED, PROCESSING hoặc WAITING. Replay idempotency key của run đã xóa trả 409.
- Lọc run đã xóa khỏi history và các endpoint owner đọc/điều khiển, kể cả result, evidence, usage và poll; không dựa vào UI để enforce. Admin hợp lệ vẫn đọc được bản ghi, evidence, usage và cost.
- Giữ nguyên dữ liệu run/evidence/usage, credits và lifetime admission; không refund. Đồng bộ thao tác delete với worker/admission để tránh race xóa run đang chạy. Nếu migration cần database, backup trước thay đổi theo quy tắc dự án.
- Với offset pagination, xóa mục trước offset hiện tại làm offset tiếp theo giảm một; contract cursor/version nếu khác cần báo T3 để tránh bỏ sót.

## T2 — QA bắt buộc

Kiểm thử xóa inactive/current, cancel, request lỗi, reload, tải thêm sau xóa, concurrent/running, cross-user và direct owner URL sau xóa; admin vẫn xem được; credits, usage, cost và lifetime count không đổi. Dùng backend thật với fixture synthetic và Chrome; không tiết lộ tài sản evaluator.

T1 cập nhật contract cuối tại tài liệu của mình; T3 đối chiếu trước khi chốt UI. Tài liệu này nằm trong worktree T3 và có thể đọc trực tiếp tại `/tmp/nl2data-product-t3/docs/ux20-session-deletion-handoff.md`.


## T2 — Ma trận audit Product QA

Các trường hợp dưới đây là **kế hoạch kiểm thử**, chưa phải kết quả đã xác minh. Dùng dữ liệu synthetic, backend và PostgreSQL disposable; chạy Chrome qua UI tích hợp. T1 công bố contract cuối và revision/migration, T3 công bố revision UI trước khi T2 chốt kỳ vọng và chạy acceptance. Không dùng dữ liệu evaluator hoặc production.

| Trường hợp | Kiểm tra và kết quả cần có |
|---|---|
| Xóa session khác session đang mở | Sau xác nhận, chỉ mục được chọn biến mất; session đang mở, nội dung và thao tác của nó không đổi. Reload xác nhận mục đã xóa vẫn ẩn. |
| Xóa session đang mở | Sau xác nhận thành công, UI rời session đã xóa, không còn hiển thị dữ liệu cũ hoặc cho thao tác với run đó; chuyển trạng thái rỗng hoặc session khác theo quyết định UI. Reload và direct URL không phục hồi session đã xóa. |
| Hủy và lỗi | Hủy xác nhận không gửi DELETE. Với 401/403/404/409/5xx, timeout hoặc mất kết nối, UI phản hồi rõ và đồng bộ lại history; không khẳng định đã xóa khi chưa biết kết quả. Kiểm retry sau response bị mất theo policy idempotency T1 chốt. |
| Trạng thái và race | Bao phủ từng trạng thái terminal, QUEUED, RUNNING và WAITING theo contract cuối; tranh chấp delete với worker, resume/abandon và hai DELETE đồng thời. Chỉ chấp nhận thứ tự hợp lệ: không có worker tiếp tục trên run đã xóa, không xóa nhầm run đang chạy, và không có trạng thái một phần. |
| Isolation và API trực tiếp | User A không thể xóa hoặc truy cập run của B; anonymous, user bị khóa và role không hợp lệ theo policy auth. Sau xóa, kiểm history, poll, result, evidence, usage, resume, abandon và các đường đọc/điều khiển owner khác bằng API trực tiếp; kết quả không lộ nội dung. Xác nhận admin hợp lệ vẫn xem run và evidence/usage/cost; user thường không dùng được admin API. |
| Pagination và nhiều tab | Xóa mục đầu, giữa, cuối trong trang đã tải, rồi load more: không lặp hoặc bỏ sót session còn lại; kiểm xóa đồng thời ở tab khác, refresh và dữ liệu rỗng. Đối chiếu offset/cursor và sắp xếp ổn định theo contract T1. |
| Bảo toàn và accounting | So sánh trước/sau trực tiếp trên DB disposable: run, messages, result, evidence, usage và liên kết admission còn nguyên; credits và lifetime admission không đổi, không có refund. Admin totals/cost và dữ liệu chưa đủ để tính cost giữ đúng; chỉ thay đổi soft-delete marker và audit event nếu contract quy định. |
| Idempotency admission | Replay cùng `Idempotency-Key` sau xóa không được tạo run mới, trừ credit lần nữa hoặc làm lộ run đã xóa; mã lỗi/hành vi cụ thể cần T1 chốt và test. Key mới vẫn theo policy admission thông thường. |
| UI accessibility | Nút xóa có tên accessible, thao tác bàn phím và focus hợp lý; confirmation nêu đúng session và hỗ trợ Escape/cancel. Trạng thái pending ngăn click lặp, lỗi được thông báo có thể nhận biết; bố cục desktop/mobile không che thao tác. |

Bằng chứng bàn giao: commit T1/T3/T2, contract cuối, migration và fixture, lệnh/kết quả backend, kết quả Chrome theo từng trường hợp, cùng mọi skip hoặc blocker. Không đánh dấu đạt từ mock UI đơn lẻ. Không deploy; T2 chỉ chạy sau khi các phần phụ thuộc tích hợp sẵn sàng.

## T1 — Contract công bố cho UI

T1 đã công bố `/tmp/nl2data-product-t1/docs/t1-session-deletion-contract.md`: DELETE trả 204 kể cả lặp lại; QUEUED, PROCESSING và WAITING trả 409; owner khác/không tồn tại 404. UI đã cập nhật để chặn cả ba trạng thái. Backend/migration còn đang được T1 kiểm thử và chưa có commit tại thời điểm ghi; T2 cần đối chiếu revision cuối trước audit.
