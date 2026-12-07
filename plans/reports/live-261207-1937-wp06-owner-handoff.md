# WP-06: bằng chứng live do owner thực hiện

**Trạng thái bàn giao:** xác nhận smoke live và readback theo báo cáo của owner; chưa đủ căn cứ tuyên bố toàn bộ acceptance WP-06 hoặc nghiệm thu tích hợp hệ thống. Không chạy lại ingestion, truy vấn trả phí hay evaluation trong phiên đóng việc này. Revision thực thi được yêu cầu là `50111a8`; kết quả bên dưới là tóm tắt do owner cung cấp, không phải log gốc do agent trực tiếp thu thập.

## Kết quả owner báo cáo

Graph `nl2data-financial`, database `nl2data`, partition key `/partition`, target `financial`, release `i1-financial-v1`:

| Vertex | Số lượng | Edge | Số lượng |
|---|---:|---|---:|
| Database | 1 | HAS_TABLE | 8 |
| Table | 8 | HAS_COLUMN | 55 |
| Column | 55 | REFERENCES | 8 |
| KnowledgeUnit | 79 | USES_COLUMN | 251 |
| | | DEPENDS_ON | 93 |
| **Tổng** | **143** | **Tổng** | **415** |

Owner báo lệnh `live` hoàn tất: dependency `K060 → K012 → K002`; Search seeds `K060`, `K012`, `K077`; knowledge được chọn `K002`, `K011`, `K012`, `K060`, `K077`; bốn dependency path; context 2.462 token; một embedding input. Giới hạn được báo: `coverage_unverified:outgoing transaction direction`. Không có chat call trong workflow này. Agent trước đó đã chạy một Search seed smoke độc lập dùng một embedding input; tổng hai input được ghi nhận cho hai lần chạy, không tính các lần khác mà owner không báo.

## Đối chiếu acceptance

| Mục | Đánh giá theo bằng chứng hiện có |
|---|---|
| KT-01–02 | Test projection và asset cục bộ đã ghi ở [journal local](../journals/2026-12-07-hon-thin-graph-wp-06-local.md); không chạy lại trong phiên này. |
| KT-03 | Theo xác nhận owner, lệnh hoàn tất và số lượng khớp. Đường `live` gọi `ingest`, readback rồi `compare` đầy đủ identity, label, endpoint và payload với projection, đồng thời đối chiếu count toàn graph với partition. Vì vậy xác nhận thành công của owner hỗ trợ kết luận readback khớp projection, không chỉ tổng số; agent không có log gốc để kiểm tra độc lập. |
| KT-04 | Có seed Search thực và retrieval tới graph cho một câu hỏi synthetic. Tóm tắt của owner không chứa query, rank hay score đầy đủ; chưa coi toàn bộ KT-04 đã nghiệm thu. |
| KT-05 | Chuỗi prerequisite `K060 → K012 → K002` đã được owner báo xác minh; kiểm soát dependency của đơn vị tổng quan không được chứng minh bằng smoke này. |
| KT-06 | Các đường district và FK nhiều hop đã có fixture cục bộ; không có bằng chứng traversal live cho toàn bộ các đường này trong báo cáo owner. |
| KT-07 | Có kết quả selection, dependency path và giới hạn coverage cho một lần chạy. Không chứng minh đầy đủ merge/history, scope và budget trong mọi tình huống. Smoke đặt budget 6.000 token; số đo 2.462 nhỏ hơn 4.000 nhưng không chứng minh enforcement của giới hạn 4.000. |
| KT-08 | Không thực hiện development hoặc formal evaluation theo phạm vi được giao. |

`coverage_unverified` là cảnh báo có chủ đích: seed hoặc similarity không chứng minh nhu cầu nghiệp vụ đã được bao phủ. Smoke không chứng minh relevance, chất lượng end-to-end, hoặc tính đúng của mọi kịch bản retrieval. `knowledge` được xác nhận còn trong metadata sau khi tạo graph riêng; không có readback nội dung trước/sau để chứng minh độc lập mọi dữ liệu của graph experiment không đổi.

## Cấu hình runtime không chứa secret

| Biến | Giá trị hoặc cách cấp |
|---|---|
| `NL2DATA_SEARCH_MODE` | `hybrid` |
| `NL2DATA_GRAPH_MODE` | `cosmos` |
| `NL2DATA_GREMLIN_CLIENT_FACTORY` | `app.integrations.gremlin.client:create_client` |
| `COSMOS_GREMLIN_ACCOUNT` | `azure-experiment-gremlin` |
| `COSMOS_GREMLIN_DATABASE` | `nl2data` |
| `COSMOS_GREMLIN_GRAPH` | `nl2data-financial` |
| `COSMOS_GREMLIN_KEY` | Cấp riêng qua cơ chế bảo mật được chấp nhận; không lưu giá trị trong Git, log, command arguments hoặc hội thoại. |
| `AZURE_SEARCH_ENDPOINT` | `https://azure-experiment-search.search.windows.net` |
| `AZURE_SEARCH_INDEX` | `nl2data-financial-v1` |
| `AZURE_OPENAI_ENDPOINT` | `https://azure-experiment-ai.cognitiveservices.azure.com` trong smoke do agent chuẩn bị; owner chưa cung cấp metadata endpoint thực của lần chạy. |
| `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` | Smoke mặc định `text-embedding-3-small`, 1.536 chiều; owner chưa cung cấp metadata deployment thực của lần chạy. |

Factory dùng Python 3.13, `gremlinpython==3.8.2`, GraphSON V2 và text query có bindings; chỉ chấp nhận account/database/graph nêu trên. Nó tạo endpoint `wss://azure-experiment-gremlin.gremlin.cosmos.azure.com:443/` và username `/dbs/nl2data/colls/nl2data-financial`. Search và embedding dùng Azure CLI identity. Chạy ứng dụng còn cần cấu hình Application DB, Financial DB và các quyền tương ứng như [hướng dẫn runtime](../../docs/local-start.md); smoke không chứng minh toàn bộ profile ứng dụng end-to-end. Driver là compatibility thực nghiệm, không phải bảo đảm hỗ trợ vendor.

Suite trước khi owner chạy: `uv run pytest -q` đạt 91 passed, 32 skipped, hai cảnh báo deprecation; Ruff phạm vi thay đổi đạt. Không chạy lại trong phiên tài liệu này. Account có free tier và database 400 RU/s shared; metadata sau tạo vẫn liệt kê `knowledge`, throughput riêng của graph mới trả `NotFound`. Dung lượng hoặc mức dùng vượt free tier vẫn có thể phát sinh phí.
