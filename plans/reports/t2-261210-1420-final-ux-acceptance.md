# T2 — Final UX Acceptance Gate

**READY FOR RELEASE** đối với các UX và regression gate đã giao, trên commit tích hợp `1c18866e91e0d0c7a87ef6da2451886a324fa46f` (code `5c148daf7eda6b4139e406daa08c7eff68d07ffd`). Không deploy. Kết quả có phạm vi synthetic/local mô tả dưới đây; không khẳng định đã chạy lại toàn bộ production acceptance hay paid inference.

| Gate | Kết quả | Bằng chứng |
|---|---|---|
| UX-01 | PASS | Chrome đo iframe khớp chiều cao body cho cả hai run. |
| UX-02 | PASS | Disclaimer trùng không có trong DOM. |
| UX-03 | PASS | Cả hai Answer hiển thị scalar 5, không có serialized result; test scalar bổ sung đạt. |
| UX-04 | PASS | Timeline Proposed dài có overflow riêng và thực sự cuộn; Baseline có vùng cuộn độc lập. |
| UX-05 | PASS | Thứ tự các component trong DOM khớp timeline API theo thứ tự đã ghi, gồm correction. |
| UX-06 | PASS | Product adapter ghi summary qua PostgreSQL cho một Baseline và năm Proposed attempts; API và DOM có question synthetic, decision, knowledge đầu vào, validation output, purpose và usage được nối theo span. Cached tokens không ghi được hiển thị Unavailable. Sentinel riêng tổng hợp không có trong evidence API hoặc DOM. |
| UX-07 | PASS | API và DOM hiển thị query `amount`, statement, source, score 1, selection K060 và quan hệ K060 DEPENDS_ON K012. |
| UX-08 | PASS | Header và cell số trong usage được căn phải trên Chrome cho cả hai run. |
| UX-09 | PASS | Duration không hiển thị phần thập phân quá dài trong fixture và trường hợp biên; cost `3e-8` và `1e-12` được định dạng thập phân, không mất giá trị. |

| Regression | Kết quả và phạm vi |
|---|---|
| Usage summary và Time breakdown | PASS trong fixture: so sánh với source production `49429b269d658b941208fd0a66a37a25944aa921` cho thấy token, attempt, text tiles và các computed style được chọn của từng phần tử khớp. Ba state duration trên mỗi run khớp API tương ứng; mã tính duration/usage không đổi. Thời gian tuyệt đối giữa hai run không cần bằng nhau. Không khẳng định pixel-perfect trên mọi viewport. |
| Results, pagination, View all | PASS: scalar 5 và style được chọn khớp production; 35 dòng thực từ SQL/PostgreSQL, trang 2/4 và modal 35 dòng khớp hai revision. |
| Authentication, ownership, containment | PASS trong fixture: identity thiếu 401, owner khác 404 cho run/result/usage/evidence; synthetic private marker không lọt evidence API hoặc DOM. Identity được tiêm; không phải kiểm chứng đăng nhập Easy Auth production. |
| Admin, Baseline, Proposed | PASS trong phạm vi targeted: hai test admin HTTP/PostgreSQL và 38 test focus đạt; Baseline, Proposed và correction chạy engine thật. Diff từ production không đổi `app/product/admin`, `app/engines`, `app/application/measurement.py`. |

## Cách kiểm chứng

Runner [hiện có](../../tests/acceptance/run_product_acceptance.sh) chạy với source archive `1c18866`, Python từ môi trường dự án theo `uv.lock`, synthetic chat/search/graph transports, product backend, ProductEvidenceModels, PostgreSQL 16 disposable và Chrome. Câu hỏi tổng hợp `how many accounts` và `total amount` được ghi và render; fixture chọn nhánh Proposed correction để tạo trace dài. Database được backup trước migration/data changes. Hai test admin đạt và runner thoát 0. Comparator hiện có đạt trên output production và integration; runner ghi nhận token Baseline 10/2/1, Proposed 50/10/5.

Chạy `pytest` nhóm answer/query, evidence, request protection, identity, admin API/cost và graph reuse: **38 passed**. `node --check`, Ruff và `git diff --check` đạt. Integration worktree sạch và HEAD không đổi sau kiểm thử; container và server do runner tạo đã dọn. Assertion UX-01/02/04/08, retrieval DOM/API, nội dung UX-06 và ba duration được tăng cường trong chính runner hiện có; không tạo hạ tầng mới.
