# Proposed core: WP-07.1–07.2

`ProposedOrchestrator.run(context)` điều phối Interpreter, retrieval, Planner, SQL Executor và Validator bằng graph MAF có điều kiện. Orchestrator cập nhật `ExecutionBoard`; agent chỉ nhận context theo trách nhiệm. `make_agents(model, run_id)` tạo Interpreter/Planner và `make_validator(model, run_id)` tạo Validator với prompt và lần gọi độc lập. Truyền Validator qua tham số `validator` của Orchestrator để bật WP-07.2; khi không truyền, kết quả dừng tại `awaiting_validation` theo interface WP-07.1.

Board giữ câu hỏi gốc, lịch sử, intent/needs, retrieval, plan, candidate, execution outcome, `validation_records`, `corrections_used`, `feedback`, `selected_result` và evidence span ID. Mỗi validation record liên kết candidate/result và, khi dùng shared `AzureModels`, invocation/model span. Trace workflow ghi validation và correction gắn candidate/result. SQL execution thành công không tự được chọn: chỉ verdict `ACCEPT` cho phép chọn result, không đánh dấu đã delivery.

Validator nhận câu hỏi, lịch sử, intent, schema, knowledge, SQL và execution evidence, không nhận ground truth. Preview giới hạn 20 hàng và 16 KiB; số hàng bỏ qua được nêu rõ, khác với `is_complete` của executor. Validator trả `ACCEPT`, `REVISE`, `CLARIFY` hoặc `CANNOT_RESOLVE`; feedback `REVISE` bắt buộc có chỉ dẫn cụ thể. Feedback lỗi SQL class 22/42 được chuyển Planner, lỗi kết nối không khởi động correction. An toàn, timeout và resource limit không được tự nới lỏng.

Quota correction là giá trị nhỏ hơn giữa hai và giới hạn profile. Khi cạn, board trả `failed:correction_exhausted`; SQL tương đương sau chuẩn hóa trả `failed:no_progress`. `CANNOT_RESOLVE` trả `failed:cannot_resolve`, lỗi hạ tầng kết nối trả `failed:infrastructure`. Lịch sử kết quả và validation không bị ghi đè; result cuối có cờ final, result được Validator chấp nhận có cờ selected. Các trạng thái này là outcome trung gian, chưa tích hợp lifecycle hoặc delivery WP-07.3.

`FixtureRetriever` chỉ dành cho dữ liệu synthetic trước WP-06, kiểm tra target/version. Trường hợp feedback yêu cầu tri thức bổ sung sẽ retrieval trong cùng lượt correction và hợp nhất có giới hạn theo ID, từ chối nội dung/provenance xung đột. `agent-framework-core==1.26.0` đã thử với Python 3.13 và dependency hiện có; owner manifest cần bổ sung và khóa package cùng transitives. Shared contracts và lockfile chưa được thay đổi.

## Bằng chứng

Ngày 07/12/2026, synthetic live WP-07.1 run `7f131914-515c-4c57-80bd-e591c071d090` đi qua Azure OpenAI và PostgreSQL local, dừng `awaiting_validation`. Lần trước `c9f5eca1-f7b0-41ef-af58-48df6df3fae0` dừng clarify, sau đó prompt Interpreter được sửa. WP-07.1 dùng 3 chat call, không retry.

WP-07.2 dùng Validator Azure OpenAI `gpt-4.1-mini`, Planner fixture và PostgreSQL synthetic: run `756c6b49-a81d-478c-b1fb-96390995e11d` và `3d57de74-4340-4e3c-a5bc-0bd3da769cdc` đều cho `REVISE` rồi `ACCEPT`, correction từ `count` sang `sum`, kết quả 5. Tổng 4/10 chat call, không retry; run thứ hai kiểm tra linkage tới invocation/model span. Evidence live lưu memory fixture; kiểm thử riêng xác nhận result và validation/correction events được lưu và đọc lại từ PostgreSQL persistence. Không suy ra tính đúng tổng quát hay ưu thế nghiên cứu từ trường hợp synthetic.

Test PostgreSQL dùng database disposable `financial`, role chỉ đọc và bảng synthetic `example(amount integer)` chứa 2, 3; truyền `WP07_TEST_CONNINFO`. Test persistence WP-07.2 yêu cầu database disposable `wp072_test` đã áp dụng migrations và `WP072_APP_TEST_URL`. Live test chỉ bật khi có `WP072_AZURE_ENDPOINT` và `WP07_TEST_CONNINFO`, dùng Azure CLI identity, tối đa hai chat call mỗi lần chạy, không retry; chỉ chạy khi còn quota được phép. Không đưa giá trị kết nối có credentials vào artifact.

WP-07.3 còn graph retrieval thật, clarification/resume cùng quota xuyên suốt, shared Response Composer và delivery. Lát cắt hiện tại chưa phải Proposed Engine hoàn chỉnh hoặc MS-04.
