# T2 — Kiểm định độc lập UX trước release

**Kết luận: FAIL; chưa đủ điều kiện release.** Code kiểm tra là `c3f7df5cd4bc219ba483fa49aedb05d4d63f5d93`; HEAD tích hợp `7ef83de` chỉ thêm báo cáo, không thay đổi code. Integration worktree không bị sửa. Không deploy hoặc gọi paid inference.

| Gate | Kết quả | Bằng chứng và giới hạn |
|---|---|---|
| UX-01 | PASS | Chrome: iframe khớp chiều cao body trên Baseline và Proposed; kiểm thử fixture còn xác nhận iframe thu nhỏ sau thay đổi nội dung. |
| UX-02 | PASS | Chrome không thấy disclaimer trùng được chỉ định; notice ước tính chi phí vẫn hiện. |
| UX-03 | FAIL | Cả hai engine trả scalar `5`, nhưng Answer chỉ nói “The query returned 1 row. See the result table for details.” Giá trị `5` chỉ nằm trong Results. Không có JSON trong Answer. `answer_message` chỉ diễn đạt scalar với bốn alias count cố định. |
| UX-04 | PASS | Chrome Proposed có 13 bước; timeline `overflow-y: auto`, chiều cao 413px và nội dung dài hơn viewport. Fixture xác nhận scroll nội bộ. |
| UX-05 | FAIL | API sắp theo thời gian: Interpreter, Graph retrieval, Planner, SQL execution, Validator, Planner, SQL execution, Validator. DOM lại hiện cả hai SQL execution ngay sau Proposed workflow, trước Interpreter; việc lồng con theo parent làm sai thứ tự đọc. Baseline cũng hiện SQL trước retrieval. |
| UX-06 | BLOCKED | Fixture W4 gọi `AzureModels` thay vì `ProductEvidenceModels` của product runtime, vì vậy không chứng minh model summaries mới. Chrome cho thấy model purpose và token usage của Proposed, nhưng Input/Output là Unavailable. Không coi dữ liệu thiếu do fixture này là bằng chứng lỗi của product adapter. Test unit adapter đạt nhưng chưa đủ chứng minh luồng tích hợp. |
| UX-07 | FAIL | Stored events có queries synthetic `amount` và `correction\nKnowledge need: amount`; API trả `queries: []` cho cả retrieval và graph retrieval, nên UI không thể hiển thị query đã ghi. Statement K060, source, score và quan hệ K060 DEPENDS_ON K012 có hiển thị. Lọc tại `_safe_queries`; không công bố payload riêng tư. |
| UX-08 | PASS | Chrome fixture kiểm tra text-align right cho cột số/cost; source áp dụng lớp right cho các ô từ Input tới cost. Phạm vi là bảng usage, không phải mọi bảng trong ứng dụng. |
| UX-09 | FAIL | Chrome hiển thị duration thực `16.781000000000002 ms` và `0.10369205847382545 ms`; không dễ đọc. Fixture xác nhận `$0.00000003` và `$0.000000000001` không ở dạng scientific, nhưng chi phí thật nhỏ chưa được chứng minh trên product runtime. |

| Regression gate | Kết quả | Bằng chứng và giới hạn |
|---|---|---|
| Usage summary | BLOCKED | Proposed synthetic hiển thị 50 input, 10 output và 5 attempts; chưa so sánh đầy đủ với revision trước về giá trị, tính toán và appearance. Baseline fixture không ghi model usage. |
| Time breakdown | BLOCKED | Giá trị hiển thị từ product usage API; chưa có so sánh baseline độc lập về tính toán và appearance. |
| Results table | BLOCKED | Hai kết quả scalar hiển thị `5`; chưa kiểm đủ kiểu dữ liệu và so sánh appearance trước/sau. |
| Pagination và View all | BLOCKED | Chrome fixture API giả đạt 40 dòng, pagination, modal, sticky header, overflow và mobile; chưa kiểm trên product API và persistence thật. |
| Authentication và ownership | BLOCKED | Test PostgreSQL xác nhận owner khác nhận 404 ở product evidence; test W4 xác nhận boundary cho run/result/evidence. Chưa xác minh toàn bộ authentication và boundary product qua Chrome. Một test production identity không chạy vì môi trường thiếu package `gremlinpython`; một test khác bị skip. |
| Admin | BLOCKED | Test API xác nhận các admin routes từ chối user; chưa kiểm chức năng admin với PostgreSQL và Chrome. |
| Baseline và Proposed | BLOCKED | Hai engine thực thi, SQL và persistence thành công; fixture cũng chạy correction, clarification, quota và typed result. Chưa so sánh đủ hành vi với revision trước, và baseline model transport không ghi usage. |

## Tái hiện và phương pháp

1. Dùng `git archive c3f7df5` để lấy code sạch. Tạo PostgreSQL 16 loopback disposable, database `w4_test`, `financial`, `t1_evidence_test`; backup từng database rỗng trước migration. Financial fixture có bảng `example(amount)` với hai dòng 2 và 3 và role chỉ SELECT. Áp dụng Alembic head.
2. Chạy `tests/product/t1/test_evidence_postgres.py`, `tests/product/t1/test_product_evidence_presentation.py`, `tests/product/t3/test_ui_routes.py`, `tests/product/t4/test_cost.py` với `W4_TEST_DATABASE_URL`, `W4_TEST_PORT`, `T1_EVIDENCE_TEST_URL` trỏ tới database tạm: **24 passed**. Test W4 thực thi engine, SQL và persistence; model/search/graph transports là synthetic. W4 sử dụng `AzureModels`, chưa dùng product model adapter.
3. Dùng product `product_runs_router`, `admin_api.router`, `AdminService` và UI router trên database W4. Sau backup bổ sung user/admission synthetic và ánh xạ owner fixture vào user đó để usage service nhìn thấy run. Principal được tiêm cho harness, không phải kiểm thử đăng nhập. Mở `/product/user` bằng Chrome, gọi `openRun` cho Baseline `initial` và Proposed `correction`, mở `trace()`, đối chiếu DOM với `/api/runs/{id}/evidence`. Query stored và projection đối chiếu riêng từ database. Ban đầu harness thiếu admin router và admission nên 404; sau khi sửa harness, usage trả 200 và trace mở: đây không phải lỗi sản phẩm.
4. Chạy `node tests/product/t3/result_table_browser.cjs 19474` với `result_table_server.py` và Chrome headless: PASS. Đây là mock API, chỉ dùng làm bằng chứng bổ sung, không thay thế run thực.
5. Suite identity/API/request protection bổ sung: **13 passed, 1 skipped, 1 failed do thiếu `gremlinpython` trong virtualenv tái sử dụng**; đây là lỗi môi trường, không quy là lỗi sản phẩm. `uv sync --offline` cũng không tạo được môi trường đầy đủ vì wheel `ruff` không có trong cache tạm. Không thay đổi skill scripts.

## Cơ sở code

- `app/product/evidence/presentation.py:29`: scalar chỉ được diễn đạt với alias và integer cho phép; còn lại trả số hàng.
- `app/web/static/product/user-wireframe.js:336`: lồng node theo parent thay vì giữ thứ tự timeline phẳng; dữ liệu API đã sort theo `started_at` tại `app/product/evidence/presentation.py:176`.
- `app/product/evidence/presentation.py:57`: query chỉ được giữ nếu mọi từ thuộc allowlist; `amount` bị loại.
- `app/web/static/product/user-wireframe.js:229`: duration dưới 1000 ms dùng số thô không làm tròn.

Không suy luận evidence lịch sử không tồn tại từ nhãn Unavailable: fixture W4 không dùng product adapter mới. Cần chạy lại với adapter thực, transport synthetic có ghi attempt cho Baseline và Proposed, sau đó kiểm containment, summary/duration, auth/admin, pagination và so sánh giao diện với revision trước. Bằng chứng Chrome là local synthetic; không có tài sản evaluator hoặc credential trong báo cáo.
