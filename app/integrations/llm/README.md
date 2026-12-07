# WP-02: adapter và bằng chứng

Adapter `AzureModels` thực hiện `invoke(ModelRequest)`, `embed(EmbeddingRequest)` theo shared ports; `invoke_typed(request, PydanticModel)` gửi JSON Schema strict và kiểm tra output với Pydantic. `PromptTemplate.load(id, path)` tính SHA-256 theo bytes của template, truyền `prompt_id` và `version` vào request; nội dung render phải được caller cung cấp riêng. Không có prompt engine trong module này.

`azure_client(endpoint, credential, timeout)` nhận Azure Identity async credential; local dùng `AzureCliCredential`, deployment dùng managed identity. Caller đóng client và credential. `max_attempts` và timeout hữu hạn; SDK retry tắt, mỗi attempt có UUID và một bản ghi usage. `EvidenceRecorder(persistence, run_id)` gọi `save_span` và `save_usage` theo shared contract; span được upsert khi mở/đóng, event gắn trong span. `parent_span_id` và `result_id` được truyền tùy chọn vào adapter; caller và persistence phải bảo đảm các ID thuộc cùng run. Lỗi lưu gây `EvidencePersistenceError`; không coi telemetry là evidence bền vững.

Mặc định không lưu prompt và response; `capture_content=True` chỉ dùng khi caller xác nhận nội dung được phép lưu. Bộ lọc che các trường credential thường gặp và bearer/API key nhận diện được, nhưng không thể xác định mọi bí mật hoặc dữ liệu riêng tư; caller phải phân loại và làm sạch nội dung trước khi bật. Không truyền thông tin xác thực hoặc tài sản evaluator vào prompt. Usage, token cache và cost không có nguồn được giữ `null`; không suy ra zero. `Pricing` nhận đơn giá theo một triệu tokens và version do caller cung cấp; nếu thiếu token cần thiết thì cost vẫn `null`. Chưa có biểu giá được duyệt cho smoke nên chưa ước tính cost. Các giá trị chỉ là ước tính, không phải hóa đơn.

## Bằng chứng kiểm chứng

Ngày 07/12/2026, local SDK `openai 2.54.0`, `azure-identity 1.27.1`, Azure CLI Credential ngoài sandbox, deployment hiện hữu `azure-experiment-ai`: run synthetic `ea4f3bbe-08d2-46e3-abfd-e134d754b8be`. Chat structured output `gpt-4.1-mini` thành công: 40 input, 5 output, 0 cached tokens; embedding `text-embedding-3-small` thành công: 3 input tokens, 1536 chiều, output tokens không được provider báo. Hai usage và hai span ghi vào fixture memory; cost chưa biết. Trước đó hai lần thử trong sandbox không xác thực được, không có usage model xác định; không có retry SDK. Live dùng một request mỗi loại sau khi xác thực ngoài sandbox.

## Bàn giao WP-01 và coordinator

- Chốt và pin dependencies `openai` và `azure-identity` trong manifest/lock do WP-00 sở hữu; hiện chỉ cài tạm khi kiểm chứng, không thay manifest.
- Nối persistence WP-01: `save_span` phải upsert theo span ID, `save_usage` ghi idempotent theo invocation ID, ràng buộc run/span/result cùng run và cung cấp truy xuất theo run/owner. Kiểm thử transaction, retry lưu, concurrency, crash và round-trip PostgreSQL thật; fixture memory không chứng minh durability.
- Tích hợp cấp phép xem evidence và chính sách nội dung; chỉ bật capture khi có quyền. Nối OpenTelemetry theo thiết kế mà không thay thế evidence. Cấp đơn giá có version và tích hợp aggregation thể hiện phần chưa biết khi coordinator thống nhất nguồn giá.
- Kiểm tra các phiên bản model/deployment thực tế và profile snapshot trong đường tích hợp; các giá trị do caller cấu hình, adapter không tự xác minh deployment version. Chạy FT-05/FT-10 và MS-01 end-to-end sau khi WP-01/WP-10 sẵn sàng.
