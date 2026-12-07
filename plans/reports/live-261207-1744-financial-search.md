# WP-04-LIVE: bằng chứng Azure Search

Ngày 07/12/2026. Baseline `284b2b5` đã fast-forward vào `feature/wp-04-knowledge`. Không merge `develop`.

## Kết quả live

- Service `azure-experiment-search`, Korea Central, Free: trước khi tạo index có 1/3 index và 63.550/52.428.800 byte storage. Index `nl2data-financial-v1` chưa tồn tại; đã tạo mới, không thay đổi index khác. Search service statistics và tạo index thành công bằng Entra; identity có Search Service Contributor và Search Index Data Contributor tại service.
- Schema readback xác nhận trường, filter, `en.microsoft`, vector 1536 chiều, HNSW cosine và profile `knowledge-vector`. Statistics sau tạo: **0 documents**, storage 0 byte. Không có dữ liệu hiện hữu cần backup trong index mới.
- Deployment `text-embedding-3-small`, model version `1`, GlobalStandard, capacity 1. Lượt gọi thực qua `AzureModels` với 79 input và `max_attempts=1` trả `429 rate_limit`; usage record đánh dấu lỗi, `input_tokens` và cost null. Không có retry, không gọi chat, không upload. Tính thận trọng 79 input đã thử trong budget 200; 121 input còn lại. Provider không cung cấp token usage hoặc chi phí cho lượt thất bại; không xác nhận được chi phí thực tế từ billing.
- Run ID `ce689e76-e14b-4640-8d2f-6260d9108bba`; invocation `526d47ee-64da-428b-bc3a-3821de239b46`. Không suy diễn nguyên nhân cụ thể của 429 từ capacity deployment. Dừng thao tác live do rate limit; không tăng quota hoặc sửa tài nguyên.

## Kiểm chứng và giới hạn

Projection cục bộ xác nhận manifest và hash canonical, physical schema, 79 ID duy nhất, 76 query-enabling, dependency hợp lệ. Chưa có readback 79 documents, đối chiếu content/dependencies/provenance live, retrieval lexical/vector/hybrid, kiểm tra filter hay retrieval evidence live. Lượt embedding có kết nối thực nhưng thất bại, do đó chưa chứng minh adapter embedding trả vector thành công. Không có kết quả retrieval để báo cáo.

Runner `app/integrations/search/live.py` chỉ tạo index mới bằng POST, từ chối index tồn tại và ledger tồn tại, giới hạn một attempt cho mỗi lần gọi, ghi evidence vào `/tmp/wp04-live-evidence.jsonl`; nó không tự resume index hiện tại. Cần xử lý capacity và thiết kế resume có kiểm schema/identity, kiểm input budget còn lại trước khi chạy tiếp; không xóa index. Token counter trong runner dùng số byte UTF-8, chỉ là giới hạn bảo thủ cho smoke, chưa phải cấu hình token counter chuẩn Baseline.

Cấu hình dự kiến, chưa được xác minh end-to-end: endpoint Search `https://azure-experiment-search.search.windows.net`, index `nl2data-financial-v1`, Search API `2025-09-01`, target `financial`, release `i1-financial-v1`, embedding endpoint `https://azure-experiment-ai.cognitiveservices.azure.com`, deployment/model `text-embedding-3-small`, 1536 chiều, hybrid native, 50 vector candidates. Search và model dùng Entra/Azure CLI; không lưu credential. Đây không phải xác nhận cấu hình Baseline runtime đầy đủ.

Kiểm thử sau tích hợp: `uv run --group dev pytest -q`: 31 passed, 12 skipped; `uv run ruff check .`: passed. Các test skip chưa được coi là bằng chứng live. Không có thay đổi Azure nào khác được thực hiện.
