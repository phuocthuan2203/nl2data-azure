# WP-04-LIVE: hoàn tất ingestion và retrieval

Deployment `text-embedding-3-small` version 1 được owner nâng lên capacity 100; kiểm tra live cho thấy 100.000 token/60 giây và 100 request/10 giây. Không thay đổi deployment hoặc index. Search `azure-experiment-search`, index `nl2data-financial-v1`, API `2025-09-01`, target `financial`, release `i1-financial-v1`, embedding 1536 chiều.

## Ingestion và readback

Search readback độc lập xác nhận **79/79** ID canonical, schema và toàn bộ content, classification, target, release, embedding model, dependency ID và provenance khớp projection được kiểm hash. Sáu tài liệu đã nạp trước đó được giữ nguyên; 73 tài liệu thiếu được nạp thêm, mỗi tài liệu dùng một embedding trên toàn bộ content, không chia/cắt/gộp. Tại thời điểm kiểm tra ngay sau upload, statistics hiển thị 75 do độ trễ; readback search đầy đủ đã trả và đối chiếu 79.

Search trả HTTP 503 khi upload; runner giữ vector trong ledger, chờ và kiểm readback trước khi thử lại, rồi tiếp tục thành công. Không có embedding retry nào. Tài liệu K105 dài nhất được nạp thành công với embedding nguyên vẹn.

## Retrieval live

Câu hỏi synthetic: “How are account transactions linked to clients and loans?” Các ID theo thứ hạng, tối đa 5:

| Chế độ | ID trả về |
|---|---|
| Lexical | K005, K095, K104, K072, K074 |
| Vector | K045, K095, K072, K106, K007 |
| Native hybrid RRF | K095, K072, K005, K104, K106 |

Các kết quả có provenance; dependency IDs được chuyển thành relationships. Kiểm tra âm tính target và release trả rỗng. Vector và hybrid đều dùng `AzureModels` thật; retrieval span ghi ID, liên kết parent-child tới model span và usage thành công cùng run `ec8abfae-93f5-444d-9de9-6bdf03250856`. Đây là smoke test kỹ thuật, không phải đánh giá chất lượng bằng benchmark.

## Usage và kiểm thử

Ledger recovery ghi 81 lượt embedding thành công, gồm 79 tài liệu và 2 truy vấn, tổng **62.456 input token**, không có lượt embedding thất bại trong recovery. Trong phần ngân sách 115 được cấp khi resume, đã dùng **75 input**, còn 40; cộng batch 79 input thất bại trước recovery, tổng số input đã thử là 160/200. Provider không ghi token/cost cho batch lỗi ban đầu; cost thực tế chưa được đối chiếu billing. Không gọi chat.

Runner bổ sung pacing và tối đa bốn lần upload khi Search 503, với backoff 30/60/120 giây và readback trước khi thử lại. Ledger `.agent/wp04-live-recovery.json` chứa vector và evidence cần được giữ ngoài Git. Kiểm thử `uv run --with tiktoken --group dev pytest -q`: 36 passed, 12 skipped; `uv run ruff check .`: passed. Test skip không phải bằng chứng live.
