# WP-07.1: Proposed core đang phát triển

Lát cắt nhận `RunContext` và trả `ExecutionBoard` qua `ProposedOrchestrator.run(context)`. Interpreter và Planner dùng `Agent` của Microsoft Agent Framework, mỗi agent chỉ nhận context theo trách nhiệm; adapter gọi `AzureModels.invoke_typed` của foundation. Orchestrator duy nhất cập nhật board bất biến, gọi retrieval, SQL Executor và persistence/evidence. `FixtureRetriever` chỉ dành cho dữ liệu phát triển synthetic và kiểm tra target/version; không thay thế graph retrieval của WP-06.

Board giữ câu hỏi gốc, lịch sử, intent/needs, lịch sử retrieval và context hiện tại, plan, candidate, outcome/result ID và evidence span ID. Thành công SQL đầy đủ trả `awaiting_validation`, không chọn hay giao kết quả; lỗi thực thi trả `execution_failed`, lỗi thành phần trả `failed:<stage>`. Clarify/refuse là outcome trung gian, chưa tích hợp Run Manager. Không có Validator, correction, response composer hay cơ chế resume; không coi đây là Proposed Engine hoàn chỉnh.

Cần owner của manifest bổ sung và khóa `agent-framework-core==1.26.0` cùng dependency transitives sau khi tích hợp. Đã thử phiên bản này với Python 3.13 và các dependency hiện khóa trong manifest; chưa sửa manifest/lock theo assignment. API dùng `Agent.run(..., options={"response_format": Model})`, `BaseChatClient._inner_get_response`, `ChatResponse`, `Message`. Điều phối hiện là code xác định; chưa dùng graph `WorkflowBuilder` của MAF, cần đối chiếu yêu cầu thiết kế trước khi coi WP-07.1 hoàn tất.

Kiểm thử PostgreSQL cần database disposable tên `financial`, role chỉ đọc và bảng synthetic `example(amount integer)` chứa 2, 3. Đặt `WP07_TEST_CONNINFO` trong môi trường an toàn, sau đó chạy `python -m pytest tests/proposed`. Không đưa giá trị kết nối có credentials vào artifact.
