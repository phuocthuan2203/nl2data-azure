# WP-07.1: Proposed core đang phát triển

Lát cắt nhận `RunContext` và trả `ExecutionBoard` qua `ProposedOrchestrator.run(context)`. Interpreter và Planner dùng `Agent` của Microsoft Agent Framework, mỗi agent chỉ nhận context theo trách nhiệm; adapter gọi `AzureModels.invoke_typed` của foundation. Orchestrator duy nhất cập nhật board bất biến, gọi retrieval, SQL Executor và persistence/evidence. `FixtureRetriever` chỉ dành cho dữ liệu phát triển synthetic và kiểm tra target/version; không thay thế graph retrieval của WP-06.

Board giữ câu hỏi gốc, lịch sử, intent/needs, lịch sử retrieval và context hiện tại, plan, candidate, outcome/result ID và evidence span ID. Thành công SQL đầy đủ trả `awaiting_validation`, không chọn hay giao kết quả; lỗi thực thi trả `execution_failed`, lỗi thành phần trả `failed:<stage>`. Clarify/refuse là outcome trung gian, chưa tích hợp Run Manager. Không có Validator, correction, response composer hay cơ chế resume; không coi đây là Proposed Engine hoàn chỉnh.

Cần owner của manifest bổ sung và khóa `agent-framework-core==1.26.0` cùng dependency transitives sau khi tích hợp. Đã thử phiên bản này với Python 3.13 và các dependency hiện khóa trong manifest; chưa sửa manifest/lock theo assignment. API dùng `Agent.run(..., options={"response_format": Model})`, `BaseChatClient._inner_get_response`, `ChatResponse`, `Message`. Điều phối dùng `WorkflowBuilder`, `executor` và `WorkflowContext` của MAF với các cạnh có điều kiện; code của Orchestrator quyết định đường đi và cập nhật board, không gọi LLM để định tuyến.

Kiểm thử PostgreSQL cần database disposable tên `financial`, role chỉ đọc và bảng synthetic `example(amount integer)` chứa 2, 3. Đặt `WP07_TEST_CONNINFO` trong môi trường an toàn, sau đó chạy `python -m pytest tests/proposed`. Không đưa giá trị kết nối có credentials vào artifact.

## Bằng chứng kiểm chứng

Ngày 07/12/2026, Azure OpenAI hiện hữu `azure-experiment-ai`, model `gpt-4.1-mini`, SQL PostgreSQL local và retrieval fixture synthetic: run `7f131914-515c-4c57-80bd-e591c071d090` đạt `awaiting_validation`, SQL trả tổng 5, candidate/result/evidence liên kết; 2 chat call, không retry. Lần thử trước `c9f5eca1-f7b0-41ef-af58-48df6df3fae0` dừng `clarify` sau 1 call; prompt Interpreter được sửa để không yêu cầu làm rõ thông tin có thể retrieval giải quyết. Tổng 3/5 chat call, 0/5 embedding call. Bằng chứng run live lưu trong memory fixture, không chứng minh durability; kiểm thử riêng dùng persistence PostgreSQL thật xác nhận result, span và ownership round-trip. Cả hai đều dùng dữ liệu synthetic, không chứng minh độ chính xác nghiên cứu hoặc hoàn thành Proposed Engine.

Kiểm thử persistence cần thêm `WP07_APP_TEST_URL` trỏ database disposable tên `wp07_test`; test chạy migration và rollback. Test live chỉ chạy khi có cả `WP07_AZURE_ENDPOINT` và `WP07_TEST_CONNINFO`, dùng `AzureCliCredential`, tối đa hai chat call mỗi lần chạy và không retry; chỉ bật khi còn quota được phép.
