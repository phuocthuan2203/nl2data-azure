# T2 — Hạ tầng kiểm định acceptance

**Sẵn sàng chạy lại; chưa sẵn sàng release.** UX-06 hiện FAIL trên run mới. Code được kiểm là `c3f7df5cd4bc219ba483fa49aedb05d4d63f5d93`; integration HEAD `7ef83de` chỉ bổ sung báo cáo. Source production đối chiếu là `49429b269d658b941208fd0a66a37a25944aa921`. T1 và T3 chưa bàn giao revision sửa lỗi cuối tại thời điểm kiểm tra.

## UX-06 và containment

Harness dùng product admission, Baseline/Proposed engine thật, `ProductEvidenceModels`, synthetic chat/search/graph transports, executor và PostgreSQL disposable. Chrome mở UI thực. Baseline có một model attempt; Proposed correction có năm. Các summary và usage đã persist, có parent/span liên kết, purpose, input field names và decision; UI hiển thị các field names, decision, token và purpose. Sentinel tổng hợp trong model response không xuất hiện tại public evidence API.

**FAIL UX-06:** cả hai engine có summary mới được ghi, nhưng UI hiển thị `Input: Unavailable` và `Output: Unavailable` trên model summary. Các field names và decision hiển thị bên dưới không thay thế được input/output có ý nghĩa. Đây không phải bằng chứng lịch sử không có sẵn. `tests/acceptance/product_browser.cjs` giữ assertion FAIL để chạy lại sau khi khắc phục.

Không có inference trả phí. Local identity được tiêm có chủ đích; các kết quả identity không chứng minh Easy Auth hoặc đăng nhập production.

## Regression so với production

| Phạm vi | Kết quả trong fixture | Giới hạn |
|---|---|---|
| Usage summary | Khớp token, attempts, text của tiles và style được chọn; Baseline 10/2/1, Proposed 50/10/5. | Không chứng minh mọi pricing hoặc appearance. |
| Time breakdown | Hai revision hiển thị processing seconds đúng theo usage API từng run; style được chọn khớp. `app/application/measurement.py` không đổi. | Không so sánh thời gian tuyệt đối giữa các lần chạy hoặc mọi trường hợp clarification. |
| Results, pagination, View all | Result scalar 5 khớp. SQL synthetic trả 35 hàng thật từ PostgreSQL; trang 2/4 và modal 35 hàng khớp hai revision. | Không phải so sánh ảnh toàn trang hoặc mọi kiểu dữ liệu. |
| Authentication, ownership, containment | Identity thiếu nhận 401; user khác nhận 404 trên run, result, usage, evidence; sentinel không lọt qua public evidence mới. | Identity là fixture, không phải kiểm chứng đăng nhập production. |
| Admin và engine | Hai test admin HTTP/PostgreSQL đạt; 28 test identity, request protection, admin API/cost, graph reuse và evidence đạt. Diff `49429b2..c3f7df5` không thay đổi `app/product/admin`, `app/engines` hoặc `app/application/measurement.py`. | Targeted regression và change-impact review, không phải toàn bộ production acceptance. |

Môi trường dự án có `gremlinpython==3.8.2` đúng manifest; test production identity trước đây lỗi do virtualenv thiếu package nay đạt trong nhóm 28 test. Đã dùng dependencies dự án, không sửa code sản phẩm.

## Chạy lại trên revision tích hợp cuối

Từ worktree T2, trích xuất source bằng `git archive` sang thư mục riêng; không dùng worktree integration đang có thay đổi dở. Không chạy script trên database hiện hữu. Script tự tạo PostgreSQL 16 disposable, backup trước migration và trước thay đổi data fixture, chạy targeted admin test, khởi động backend cùng Chrome rồi dọn tài nguyên. Cần Docker, Chrome, Node và Python 3.13 với dependencies theo `uv.lock`.

```bash
FINAL_COMMIT=c3f7df5 # Thay bằng commit tích hợp cuối
mkdir -p /tmp/t2-final-source
git -C /tmp/nl2data-product-integration archive "$FINAL_COMMIT" | tar -x -C /tmp/t2-final-source
SOURCE_ROOT=/tmp/t2-final-source \
PROJECT_PYTHON=/home/thuannp6/development/nl2data-azure/.venv/bin/python \
ACCEPT_OUTPUT=/tmp/t2-final-observations.json \
tests/acceptance/run_product_acceptance.sh
```

Dùng output path mới mỗi lần; script trả exit 1 khi một acceptance gate FAIL nhưng vẫn ghi observations JSON. Kiểm định hiện tại tái hiện FAIL UX-03, UX-05, UX-06, UX-07 và UX-09; UX-03/07 thuộc T1, UX-05/09 thuộc T3. UX-06 cần được điều phối sửa theo phát hiện mới. Không coi T1/T3 đã khắc phục UX-06 nếu chưa có bằng chứng.

Đối chiếu production: archive `49429b269d658b941208fd0a66a37a25944aa921` vào thư mục mới, chạy cùng script với `ACCEPT_MODE=production` và output path khác, rồi chạy `node tests/acceptance/compare_regressions.cjs <production.json> <final.json>`. Comparator chỉ so sánh các observation được ghi trong test, không thay thế visual regression toàn diện.

Kiểm tra cuối: 28 test tập trung và 2 admin PostgreSQL đạt; syntax và Ruff đạt; Chrome acceptance trên code hiện tại cố ý trả FAIL như trên. PostgreSQL container, Chrome và server do script tạo đã dọn. Integration worktree không thay đổi.
