# Projection và Azure AI Search

Projection `app.knowledge.documents.projection.project()` kiểm hash các file release và physical schema theo manifest, rồi tạo 79 tài liệu theo K-ID. Mỗi tài liệu chứa phát biểu, grounding, điều kiện, quyền sử dụng và closure prerequisite cùng vai trò; prerequisite lặp được thay bằng tham chiếu tới bản đầy đủ đã xuất hiện trong context. Provenance được giữ riêng. Đây là projection tĩnh, không duyệt graph khi truy xuất. Các bản ghi exclusions và dispositions không trở thành facts; structural schema đầy đủ được cấp riêng cho engine từ catalog. Target của shared contract là `financial`, còn dataset ID trong manifest là `bird_minidev_financial`.

`AzureSearchRetriever` thực hiện `Retriever` với transport và `Embedder` được cấp từ bên ngoài. Cần tạo instance theo run vì `RetrievalRequest` chưa có `run_id`; caller cấp bộ đếm token phù hợp với model. Mặc định dùng hybrid native RRF, 50 vector candidates, model `text-embedding-3-small` và 1536 chiều; `max_items` và `token_budget` đến từ request. Có thể chọn `lexical` hoặc `vector` qua cấu hình. Adapter trả nội dung, rank, score, provenance và dependency ID; không tự tạo graph hoặc cung cấp structural schema. Phải ghi usage từ WP-02 tại adapter embedding; không coi điểm RRF của các query khác nhau là cùng một thang.

`AzureRestTransport` nhận callable cấp bearer token, không tự lấy key hay cấu hình xác thực. Production cần kết nối WP-02, credential provider được owner cho phép, recorder usage/evidence và bộ đếm token thật. Cấu hình model phải khớp giữa lập chỉ mục và truy vấn; trường `embedding_model` cho phép lọc và phát hiện sai lệch, nhưng nhãn không chứng minh nguồn gốc vector.

## Chuẩn bị cục bộ

Các lệnh sau không kết nối Azure và không sửa index:

```bash
uv run python -m app.integrations.search.tool schema INDEX_NAME > /tmp/search-schema.json
uv run python -m app.integrations.search.tool documents > /tmp/knowledge-documents.json
uv run python -m app.integrations.search.tool upload /tmp/knowledge-vectors.json > /tmp/search-upload.json
```

`knowledge-vectors.json` là object ánh xạ K-ID sang vector 1536 số, được tạo bằng cùng model từ WP-02. `embed_documents` dùng `Embedder` contract để tạo mapping và trả usage, nhưng WP-02 chưa tích hợp. `upload` kiểm tra đúng tập ID, chiều và giá trị hữu hạn. Payload gồm tài liệu và embedding nên chỉ lưu ở vị trí phù hợp với quyền truy cập.

Thay đổi closure cần cập nhật 12 document K060, K072, K073, K077, K097, K101, K102, K103, K105, K106, K107 và K108. Trước khi chuyển runtime sang projection mới, tạo embedding từ chính content mới cho 12 document này; chỉ tái sử dụng 67 vector còn lại nếu xác minh content byte-for-byte và nguồn model. Chuẩn bị mapping đủ 79 ID, chạy ba lệnh offline ở trên và kiểm tra payload. Sau khi owner cấp quyền và chi phí, nạp vào index thay thế bằng các lệnh ở phần dưới, kiểm tra từng upload và readback đủ 79 document, kiểm tra hybrid query rồi mới đổi cấu hình runtime theo quy trình được duyệt. Không chạy `app.integrations.search.live` để ghi đè: công cụ đó chủ ý từ chối document hiện hữu không khớp. Các bước embedding, upload, chuyển cấu hình và restart chưa được thực hiện.

## Sau khi được owner cho phép

Owner cần cấp quyền data-plane phù hợp cho identity và cho phép tạo index/ingest trước khi chạy. Không dùng các lệnh này trong assignment hiện tại. Với Azure CLI đã đăng nhập bằng identity được phép, thay các placeholder và kiểm tra tên index, endpoint, model, chi phí và giới hạn dịch vụ trước khi thực hiện:

```bash
az rest --method post --resource https://search.azure.com --url "https://SERVICE.search.windows.net/indexes?api-version=2025-09-01" --body @/tmp/search-schema.json
az rest --method post --resource https://search.azure.com --url "https://SERVICE.search.windows.net/indexes('INDEX_NAME')/docs/search.index?api-version=2025-09-01" --body @/tmp/search-upload.json > /tmp/search-upload-response.json
uv run python -m app.integrations.search.tool verify-upload /tmp/search-upload-response.json
az rest --method post --resource https://search.azure.com --url "https://SERVICE.search.windows.net/indexes('INDEX_NAME')/docs/search.post.search?api-version=2025-09-01" --body '{"search":"*","top":1000,"select":"id,target,knowledge_version,embedding_model,content,classification,dependency_ids,provenance"}' > /tmp/search-readback.json
uv run python -m app.integrations.search.tool verify-readback /tmp/search-readback.json
```

Readback kiểm tra chính xác 79 ID, metadata và nội dung, đồng thời từ chối response phân trang chưa thu thập đủ. Công cụ kiểm tra phản hồi ingestion theo từng ID, kể cả lỗi một phần. Cần kiểm chứng live hybrid query riêng và đối chiếu model/vector; readback không chứng minh chất lượng retrieval hay nguồn gốc embedding. Index có dữ liệu khác target/release cần được xử lý riêng trước khi dùng lệnh readback toàn index ở trên.

## Tích hợp evidence theo run

`EvidenceSearchRetriever` nhận transport, `EvidenceRecorder` theo run và factory `embedder_for_span(parent_span_id)`. Factory tạo `AzureModels` với cùng recorder và `parent_span_id`; mỗi truy xuất ghi span `retrieval`, các K-ID được chọn và giới hạn, còn embedding ghi span con cùng usage bền vững. Caller tạo adapter riêng cho từng run và cấu hình cùng model, deployment, kích thước với index; không dùng dataset ID thay target. Fixture kiểm chứng liên kết cục bộ, không chứng minh Azure Search hay embedding live. Lỗi persistence được báo cho caller, không coi retrieval là thành công nếu thiếu evidence.
