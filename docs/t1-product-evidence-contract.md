# Contract answer và execution evidence cho T0/T3

Contract tại nhánh `product/t1-evidence`, kế thừa `2050e36` và integration `e9b12b8`; chưa deploy. `GET /api/runs/{run_id}/evidence` yêu cầu principal ACTIVE và owner match; run của người khác trả 404. `GET /api/runs/{run_id}` và lần admit idempotent trình bày lại answer từ result đã giao, không tạo model call và không sửa bản lưu. Bốn scalar count public giữ câu nêu số; scalar một ô khác hiển thị label an toàn và giá trị được giao, giữ decimal chính xác và phân biệt NULL với 0; kết quả nhiều dòng/cột có số dòng và bảng qua `/result`, kết quả không đầy đủ được đánh dấu. Clarification, refusal và failure giữ response của engine.

## Usage summary và thời gian

`usage_summary` và `durations` giữ nguyên object, giá trị, null và phép tính từ `RunManager.evidence`; instrumentation bổ sung không thay cách tính. UI T3 tiếp tục lấy Usage summary, cost và Time breakdown từ API usage hiện tại, không suy ra thời gian bằng tổng span. `usage` trong evidence là attempt đã lọc, liên kết bằng `span_id` và `invocation_id` thực; gồm `kind`, `purpose`, model khi khớp model public đã biết, `status`, token counts, `duration_ms` và `estimated_cost` nếu có. Không có thông tin thì null; không đưa deployment/request ID hoặc giả định model. Legacy `spans[].attributes.kind` được giữ cho UI usage.

## Execution timeline

`timeline[]` sắp theo thời điểm bắt đầu, gồm `id`, `parent_id`, `sequence`, `component`, `responsibility`, `operation`, `status`, `started_at`, `ended_at`, `duration_ms`, `model_purpose`, `input_summary`, `output_summary` và `events`. `parent_id` chỉ là parent thực được ghi; span không có parent vẫn root. Không suy thời gian hoặc quan hệ từ thứ tự. Lặp event/attempt/iteration được giữ; song song có thể overlap.

`model.invoke` có tên Interpreter, Planner hoặc Validator nếu `prompt_id` tương ứng đã ghi; embedding có purpose retrieval. `product.model_summary` là instrumentation mới chỉ có từ run sau tích hợp, parent là `model.invoke` thực, ghi `model_summary.data.input_fields`, `input_knowledge_ids`, `decision`, `requirement_count`, `public_sql` khi có. `input_knowledge_ids` nghĩa là được đưa vào input model, không khẳng định model thực sự sử dụng. Không có system prompt, full input, model reasoning hoặc raw output. Run lịch sử không có trường này phải hiển thị unavailable.

Events có `kind`, `occurred_at`, `data`. Knowledge/retrieval có `retrieved_ids`, `items`, `queries`; graph có `selected_ids`, `selected_items`, `recorded_path_count`, `relations`, `knowledge_edges`, `queries`. Item lấy statement từ canonical **đúng version và hash**, gồm `id`, `title` do hệ thống tạo từ chủ đề, `statement`, `source`, `source_version`, `rank`/`score` khi được ghi. Source là nhãn release, không phải provenance thô. Snapshot observations và statement chứa pattern có thể là định danh dài/URL/email bị ẩn. Khi release thiếu, hash/version sai hoặc item bị ẩn, không tạo statement thay thế.

`queries` chỉ gồm chuỗi truy xuất **thực sự ghi**, nếu từng từ thuộc từ vựng nghiệp vụ an toàn và chuỗi không chứa số/ký tự đặc biệt; query còn lại bị ẩn để tránh lộ record, credential hoặc private benchmark. Không dựng query thay thế. `selected_ids` phản ánh graph selection đã ghi, không đồng nghĩa consumed. Knowledge edges chỉ gồm quan hệ `DEPENDS_ON` giữa hai K-ID đã ghi; các graph path/constraint thô không được công bố. `validation` cho verdict và số requirement theo status được ghi, không đưa rationale dạng reasoning tự do. Correction có attempt/source; attempt có invocation ID thực; SQL candidates có result ID, status, flags, row count khi có và SQL public hoặc null. Không có lý do an toàn hoặc quan hệ ownership đã ghi thì hiển thị unavailable.

`spans` legacy không chứa event/attribute thô; ngoại lệ duy nhất là `kind` chat/embedding. Không đưa request/response model, nội dung prompt, evidence validation tự do, metadata benchmark hay provenance thô ra API. Result endpoint vẫn là nguồn bảng được giao và có owner check.

## Review T3 và release gate

Wireframe được duyệt: `/tmp/nl2data-product-t3/wireframes/execution-evidence.html`. Commit T3 `a277496` đọc contract `2050e36`, hiện renderer chỉ hiện K-ID và loại relation; chưa hiển thị `items`, statement, source, score, query hoặc `model_summary.input_fields`/`input_knowledge_ids`. Vì vậy UX-06/UX-07 chưa hoàn tất và không được coi commit đó là final UX refinement. T3 cần cập nhật renderer trên branch của mình, bảo toàn Usage summary và Time breakdown, sau đó T0 tích hợp và chạy browser test với backend, evidence persistence và PostgreSQL disposable thực cho Baseline, Proposed, correction và run dài. Fixture mock API đơn lẻ không chứng minh integration. Chín UX requirements chưa được xác nhận đầy đủ trong phiên T1 này; không deploy.

## Hạn chế chứng cứ

Không truy cập production evidence trong phiên này. Một số query, snapshot observation và rationale được ẩn theo boundary; graph physical paths không được phơi bày. Parent của model invocation hoặc liên hệ giữa stages có thể thiếu trong trace lịch sử; không gắn dựa vào thời gian. Instrumentation mới ghi thêm model summary sau invocation thành công nhưng không thay prompt, routing, retrieval, validation hay research engine; cần review phần tích hợp `app/main.py` bởi T0. Nên kiểm thử `usage_summary`/`durations` bằng PostgreSQL và so sánh trước/sau, không thay UI tính toán.

## Kiểm thử backend và review hiện tại

Bộ focused cuối: 32 passed trên code cuối, gồm PostgreSQL disposable đã backup, hai engine với external transports synthetic, Proposed correction, permission raw/public synthetic, owner isolation, projection/canonical tamper, model retry và Usage/Time equality; hai cảnh báo deprecation từ dependency. PostgreSQL disposable đã được dọn. Kiểm thử này không gọi paid inference và không thay thế UX test bằng browser với frontend tích hợp.

Review `a277496` so với wireframe và evidence thực đã persist trong fixture PostgreSQL: renderer có parent/timing và ID, nhưng chưa dùng `items`, `selected_items`, `queries`, `score`, `input_fields`, `input_knowledge_ids` hoặc `knowledge_edges`; UX-06/UX-07 còn thiếu. Các evidence vốn không ghi parent, rationale công khai hoặc query an toàn vẫn unavailable, kể cả sau thay đổi này. Chưa kiểm chứng toàn bộ chín UX, chưa có browser test T3 trên backend tích hợp thật và chưa nghiệm thu Q01/Q02 production; không release chỉ dựa vào mock API.


## Sửa UX-03 và UX-07 theo kiểm định T2

Scalar ngoài bốn alias được trình bày từ ô đã giao với label, bao gồm số âm, zero, decimal và NULL, không gọi model hoặc JSON serialize. Query `amount` và `correction\nKnowledge need: amount` được giữ nguyên; allowlist bổ sung từ vựng nghiệp vụ như amount, interest, balance, payment và district. Query chứa số, email, punctuation không được phép, từ ngoài allowlist hoặc quá dài vẫn bị ẩn; không cam kết mọi câu truy vấn arbitrary được hiển thị. Usage summary và durations không thay đổi.

## UX-06: tóm tắt input/output model thực

Với span `product.model_summary`, `input_summary` có thể gồm `fields`, `knowledge_ids`, `question`, `intent`, `knowledge_needs`, `sql`, `execution_status`; `output_summary` có thể gồm `decision`, `intent`, `knowledge_needs`, `sql`, `requirement_count`, `requirement_status_counts`. Giá trị xuất hiện chỉ khi được ghi trong input/output thực và qua disclosure filter; `question`, `intent`, `knowledge_needs` chỉ giữ chuỗi thực được allowlist; SQL chỉ hiện nguyên văn khi qua Research SELECT validation và disclosure filter; xem [contract mới](t1-evidence-quality-handoff.md). Không ghi hoặc trả prompt, rationale tự do, credential hay record hạn chế. `fields` là tên trường có thật, không phải nội dung trường. Nếu không có dữ liệu an toàn, summary là null; trace lịch sử không có evidence mới không được tự điền.

T3: tại `trace()` trong `user-wireframe.js`, đoạn hiển thị `Input`/`Output` hiện chỉ đọc `query_count`/`retrieved_count`/`selected_count`, nên span model có summary vẫn hiển thị Unavailable. Giữ nguyên logic retrieval hiện hữu; bổ sung nhánh `item.operation === 'product.model_summary'` dùng các trường trên, render bằng `textContent`, liệt kê question/intent/knowledge IDs và các loại input đã ghi; output liệt kê decision, intent, needs, SQL public và requirement count khi có. Không in `null` thành sự kiện và không suy dữ liệu từ prompt type. Các span còn lại giữ nguyên cách hiển thị; không đổi Usage summary, Time breakdown hoặc thứ tự T3 đã sửa. Sau khi tích hợp T1 và T3, chạy lại runner T2 với cả Baseline và Proposed; không coi placeholder hoặc field names đơn thuần là PASS.
