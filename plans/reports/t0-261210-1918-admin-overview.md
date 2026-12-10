# T0 — Admin Overview

## Chẩn đoán

- Application luôn Unknown vì giao diện truyền `null`; `/healthz` đã kiểm tra readiness của Run Manager. Màu health bị gán cố định neutral. Badge cost không cập nhật theo completeness.
- Truy vấn chỉ đọc các run có Product admission trên revision production `nl2data-product--autoapproval20261210`: 16 run, gồm một run `WAITING` (`b9eba3ac-d2b2-43a8-a1ea-872184fad97a`). Run chưa terminal làm `evidence_complete=false`, nên subtotal hiện tại là Partial; đây là giới hạn có chủ ý cho các attempt tương lai, không phải mất số đo đã ghi.
- Các attempt chat có input, output và cached tokens; embedding có input, output/cached không được ghi và không cần cho mức giá embedding hiện tại. Mapping model version/deployment khớp hai price record. Không thấy model span thiếu usage, attempt event thiếu usage, hoặc attempt status lỗi trong dữ liệu đã kiểm tra. Một run FAILED có các model attempt thành công. Không tìm được measurement cần hoặc có thể khôi phục; không sửa database. Giới hạn: evidence đã lưu không chứng minh provider chưa từng có attempt không được ghi.

## Thay đổi và kiểm chứng

- Giao diện gọi `/healthz`, ghi thời điểm nhận kết quả, phân biệt live readiness với dependency observation; HTTP 503 là Failure, không thể kiểm chứng là Unavailable. Màu status dùng semantic hiện có; cost Partial có giải thích và hướng kiểm tra run evidence, không đổi phép tính hay billed cost.
- 13 kiểm thử Python tập trung cho cost, quyền admin và UI routes đạt. Chrome headless với fixture: readiness thành công, thất bại, unavailable, timestamp, màu dependency và cost complete/partial/unavailable đạt. Không chạy inference.
- Trước rollout cần giữ admission và database nguyên trạng: Run Manager dùng advisory lock độc quyền, revision cũ giữ lock đến khi dừng, revision mới không thể ready đồng thời. Restart khi có run PROCESSING có thể đánh dấu run interrupted; admission đang mở nên kiểm tra một thời điểm không bảo đảm không có run mới. Cần đường rollout an toàn được xác minh trước khi chuyển traffic.
