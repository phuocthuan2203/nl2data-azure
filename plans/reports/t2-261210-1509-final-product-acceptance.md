# T2 — Final Product Acceptance

**NO-GO cho production release:** các gate approval và UX dưới đây đạt trong phạm vi kiểm thử cục bộ, nhưng Research–Production parity chưa được chứng minh trên data plane production. Commit kiểm tra `1ee980e381e6d91d08c0fe1a6ed7f544ee8457f7` (code `13ca9886f3126ff82c938ce198c3d229db42e7cc`). Không deploy hoặc thay đổi Azure.

## User Approval

| Gate | Kết quả | Bằng chứng |
|---|---|---|
| Google user mới thành pending | PASS | Product backend nhận Google `VerifiedIdentity` tổng hợp; `/api/me` trả PENDING và Chrome khóa submit. Chưa đăng nhập Google/Easy Auth thật. |
| User thường hiện hữu migrate thành pending | PASS | Migration `0060` → `0070` trên PostgreSQL disposable: USER ACTIVE → PENDING; ADMIN ACTIVE và USER DISABLED giữ status. |
| Pending không submit hoặc clarify | PASS | Chrome/direct API submit trả 403; PostgreSQL test xác nhận clarify của WAITING run bị 403. |
| Admission bị từ chối không trừ credit | PASS | Đối chiếu `/api/me` trước/sau 403 trong Chrome và PostgreSQL test. |
| Admin approve và revoke | PASS | Cả hai nút admin thật trong Chrome gọi backend và cập nhật persisted status. |
| User đã duyệt chạy hai engine | PASS | Baseline và Proposed hoàn tất qua product API, model transport synthetic và PostgreSQL. |
| Stale session/direct API sau revoke | PASS | API chặn submit, clarify, result và evidence; Chrome làm mới status, xóa answer/trace đang mở và khóa submit. |
| Pending không lấy answer, rows hoặc evidence tương đương | PASS | Poll ẩn response; result/evidence của owner trả 403, kể cả run từng trả 35 rows. `ab1941c` cũ từng lộ `candidates[].row_count=35`; đã tái hiện và xác nhận sửa trên `1ee980e`. |
| History và credits giữ nguyên | PASS | Migration test giữ history/17 credits; approve/revoke giữ history và credits còn lại trong Chrome. |
| User không tự approve | PASS | User PATCH admin endpoint nhận 403. |
| Admin hoạt động | PASS | Admin UI approve/revoke và hai test admin HTTP/PostgreSQL đạt. |
| Migration và rollback fail-closed | PASS | Database được backup trước từng thay đổi; downgrade 0070 → 0060 chuyển PENDING thành DISABLED, giữ 28 credits. |

## Product, UX và regression

| Gate | Kết quả | Phạm vi |
|---|---|---|
| Research–Production parity | BLOCKED | Local: 10 test snapshot đạt, bao gồm schema/executor, grouping, join, subquery và read-only; Q03/Q04 × hai engine chạy qua product API/Chrome trên snapshot pin, tổng lần lượt 1.056.320 và 682. SQL do synthetic transport cung cấp, không chứng minh model thật. T0 ghi Financial MI production chưa có raw SELECT và 12 graph payload K-ID từng khác; chưa xác minh đầy đủ Search/graph live và các quyền sau grant. |
| UX-10 — Q03/Q04 | PASS cục bộ | Bốn lượt engine/question trên snapshot thật cục bộ và DOM kết quả đạt. Không khẳng định kết quả inference production. |
| UX-11 — outcome/lifecycle | PASS | Product backend/Chrome kiểm ANSWERED và FAILED; test fixture browser bao phủ các outcome khác. |
| UX-12 — outcome evidence/navigation | PASS | Failure thật có summary và không gán component khi không có evidence; fixture kiểm terminal, recovered và cuộn tới event. |
| UX-13 — retrieval details | PASS | Product API/Chrome kiểm query, statement, score, source, selection, graph; test fixture bổ sung unavailable và nhiều ID. |
| UX-14 — history | PASS | History/credits giữ qua revoke trên product backend; fixture browser kiểm trang tiếp theo, deduplicate và retry. |
| UX-01–09 | PASS | Runner product/backend/PostgreSQL/Chrome trên commit cuối đạt toàn bộ assertions. |
| Usage summary, Time breakdown, Results, pagination, View all | PASS | Observations token, result, pagination và computed styles được chọn khớp revision đã được T2 kiểm `1c18866`; ba duration khớp API mỗi run. Không tuyên bố so sánh pixel-perfect mọi viewport. |

## Phương pháp và giới hạn

Runner acceptance hiện có được mở rộng, không thay code sản phẩm. Identity là Google `VerifiedIdentity` synthetic; chưa kiểm phiên Google/Easy Auth live. PostgreSQL disposable có backup trước migration, seed, data và rollback; Chrome dùng profile riêng. Test focused trên commit cuối: **45 passed, 1 skipped** (snapshot không cấu hình trong lượt đó; test snapshot riêng **10 passed**), hai test admin PostgreSQL đạt, test migration/approval **1 passed**, browser fixture đạt. Model/Search/graph transport là synthetic, không paid inference.

Lần restore snapshot đầu dùng entrypoint image sai, lần sau thiếu host rule nên test connection thất bại; đã sửa cấu hình fixture và chạy lại đạt, không thay sản phẩm. Source integration sạch và không đổi. Container và các process do phiên này tạo được dọn.

Production access-level, quyền phân phối dữ liệu record-level, Financial MI thực và Search/graph live phải được owner/integration xử lý theo [bàn giao T0](/tmp/nl2data-product-integration/plans/reports/t0-261210-1509-approval-release.md) trước quyết định release. Không tự cấp phát/sửa Azure. Không có bằng chứng mới thay thế kết quả kiểm chứng live còn thiếu.
