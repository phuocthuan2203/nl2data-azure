# T1 — Kiểm tra grounding và chất lượng SQL Baseline

## Kết quả và giới hạn

Revision gốc `116c2cf17fe14a9b3f66e047a8ca0dbf5c3fa9c7`, branch `post-r3/T1`. Assignment được cung cấp trong phiên; không có `.agent/assignment.md` hoặc checkpoint trong worktree. Không dùng benchmark, provider, database ứng dụng hay tài nguyên Azure.

56/70 observation sai là bằng chứng chất lượng SQL thấp, không xác định được nguyên nhân ở retrieval hay model. Kiểm tra offline không có model thực và không tiếp cận observation riêng, nên chưa tái hiện được lỗi sản xuất cụ thể hoặc chứng minh prompt thay đổi sẽ cải thiện chất lượng. Không sửa production theo giả thuyết; không thêm planner, validator hoặc vòng sửa vào Baseline.

## Truy vết và bằng chứng

| Ranh giới | Kết quả kiểm tra |
|---|---|
| Canonical → document | Projection chứa statement, physical grounding, scope, điều kiện sử dụng và dependency lồng nhau; test projection hiện có đối chiếu canonical. |
| Search → context | Retriever kiểm target/version, chọn tối đa 10 item trong budget 4.000 token; Baseline đưa schema đầy đủ được cấu hình, question, clarification, item và retrieval limits vào một model request. Budget hoặc retrieval có thể bỏ tri thức cần thiết; không thể suy ra recall từ test fixture. |
| Evidence → generator | Test mới so sánh nguyên item, mã dependency và schema giữa retrieval, event `knowledge` và payload model. Điều này xác nhận đường truyền fixture, không xác nhận tri thức phù hợp luôn được truy xuất hoặc model sử dụng. |
| SQL → delivery | Baseline nhận SQL từ model, gọi executor, lưu SQL và typed result đầy đủ, chọn result thành công và trả reference cho composer; Run Manager chịu trách nhiệm đánh dấu delivered. Không có semantic validator theo định nghĩa nghiên cứu. |

## Đối chứng độc lập

`tests/baseline/test_offline_grounding_pipeline.py` dùng schema, dữ liệu, rule và kết quả kỳ vọng tự tạo. Ba cặp SELECT so sánh population/LEFT JOIN và NULL, quan hệ một-nhiều/aggregation, cùng output shape và tie-break ordering. Các candidate sai đều parse thành SELECT hợp lệ nhưng cho kết quả khác kỳ vọng. Candidate đúng đi qua Baseline với model scripted, SQLite in-memory và typed serialization đến selected result/reference. Đây là tái hiện *dạng lỗi SQL* có chủ đích, không phải tái hiện output model hoặc lỗi production đã quan sát.

Lệnh kiểm tra: `/home/thuannp6/development/nl2data-azure/.venv/bin/python -m pytest -q tests/baseline tests/knowledge/test_projection.py tests/knowledge/test_context_selection.py tests/sql/test_executor.py` → **44 passed, 4 skipped**, một cảnh báo deprecation upstream. Các test cần PostgreSQL riêng bị skip. Lần chạy đầu của fixture mới phát hiện kỳ vọng sai do dữ liệu chưa có account không có loan; đã thêm account độc lập và chạy lại thành công.

## Phụ thuộc và kiểm chứng còn thiếu

- T2: cần đo recall và truncation retrieval trên fixture độc lập, bao gồm dependency và giới hạn budget; không suy đoán thay đổi Search từ kết quả này.
- Cần PostgreSQL test riêng được cấp và model inference được phép trong một assignment khác để đo execution types PostgreSQL và translation thực tế; SQLite và model scripted không chứng minh hai điểm đó. Không kết nối database đang chạy hoặc thay đổi tài nguyên để lấp khoảng trống.
- T0: evidence hiện có liên kết retrieval, SQL candidate và result; attribution semantic cần đánh giá độc lập, không được suy từ trạng thái thực thi thành công. Nếu cần contract attribution mới, coordinator phải quyết định.
