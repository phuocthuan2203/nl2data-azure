# UX-20 — Contract cho T3, T2 và T0

`DELETE /api/runs/{run_id}` là soft delete do chủ run yêu cầu. Thành công và lặp lại trên cùng run trả **204 No Content**; run không tồn tại hoặc không thuộc user trả 404; run `QUEUED`, `PROCESSING` hoặc `WAITING` trả 409. Identity và trạng thái account vẫn được backend kiểm tra. Không có hoàn credit.

Sau 204, user history và phân trang loại run; các API User lấy poll, result, evidence, usage, clarification và abandon trả 404. Không mở lại run bằng idempotency key cũ; tạo câu hỏi mới cần key mới. ADMIN vẫn thấy run, measurement và evidence; bản ghi, usage, cost, admission và lifetime counter được giữ nguyên. Đây là xóa khỏi sidebar, không xóa vật lý.

T3 gọi endpoint sau thao tác xóa và bỏ session khỏi danh sách sau 204, xử lý 409/404; không tự xóa run đang hoạt động hay đang chờ clarification. T2 kiểm thử PostgreSQL, ownership, idempotency, lifecycle race, pagination, direct endpoints và accounting. Migration `0090_session_soft_delete` nối sau `0080_concurrent_run_limit`; T0 backup trước migration và phối hợp release. Bản contract này công bố sớm, trạng thái kiểm thử và commit sẽ cập nhật khi hoàn tất.

Kiểm thử đã hoàn tất trên PostgreSQL disposable: 204/idempotency song song, 404 ownership, 409 cho PROCESSING/WAITING, race lifecycle, pagination, direct API, Admin evidence và usage/cost có giá khác zero; credit và số admissions không đổi. T2 runner PostgreSQL/Chrome cũng đạt regression User/Admin evidence. T0 bổ sung chốt migration: downgrade giữ lock và từ chối khi còn marker `deleted_at`, tránh làm session đã ẩn xuất hiện lại; khi không có marker thì downgrade được. Rollback ưu tiên giữ schema `0090` và binary còn enforce soft deletion; quy trình cụ thể tại báo cáo tích hợp. Không deploy.
