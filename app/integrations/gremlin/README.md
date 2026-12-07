# Graph projection và Cosmos Gremlin

`app.knowledge.graph.projection.project()` kiểm tra release qua projection WP-04 và tạo graph xác định, cùng target `financial` và version `i1-financial-v1`. Vertex dùng partition `/partition` có giá trị `financial:i1-financial-v1`; nội dung phức tạp được lưu JSON chuẩn trong thuộc tính `payload`. `CosmosGremlinGraph` nhận transport và scope; `DriverTransport` bọc client Gremlin do caller tạo, không tìm credential. `ingest` kiểm tra toàn bộ dữ liệu hiện hữu trong partition, từ chối thừa hoặc sai khác, chỉ thêm phần thiếu, rồi so sánh từng vertex, edge, endpoint và thuộc tính. Không xóa hoặc thay thế dữ liệu khác. Không chạy hai tiến trình ingest đồng thời vào cùng partition: thao tác kiểm tra và ghi không phải transaction.

Để tạo projection cục bộ:

```bash
uv run python -m app.integrations.gremlin.tool project > /tmp/financial-graph.json
```

Sau khi owner cho phép tạo và ghi graph riêng `nl2data-financial` với partition key `/partition`, cấu hình `COSMOS_GREMLIN_ACCOUNT=azure-experiment-gremlin`, `COSMOS_GREMLIN_DATABASE=nl2data`, `COSMOS_GREMLIN_GRAPH=nl2data-financial` và cấp `COSMOS_GREMLIN_KEY` qua secret manager được owner chọn. Không đưa key vào câu lệnh, Git hoặc hội thoại. Factory chỉ chấp nhận graph riêng này, không trỏ tới graph experiment `knowledge`. Hai lệnh dưới kết nối tài nguyên thực; lệnh đầu ghi dữ liệu:

```bash
uv run python -m app.integrations.gremlin.tool ingest --client-factory app.integrations.gremlin.client:create_client
uv run python -m app.integrations.gremlin.tool verify --client-factory app.integrations.gremlin.client:create_client
uv run python -m app.integrations.gremlin.tool traversal --client-factory app.integrations.gremlin.client:create_client
uv run python -m app.integrations.gremlin.tool search-smoke --client-factory app.integrations.gremlin.client:create_client
uv run python -m app.integrations.gremlin.tool live --client-factory app.integrations.gremlin.client:create_client
```

Client được đóng sau khi chạy; không lưu credential trong file, log hoặc câu lệnh. Chạy `verify` sau ingest và khi kiểm tra lại. `traversal` đọc vertex và dependency có giới hạn cho chuỗi K060 → K012 → K002, đối chiếu dữ liệu với projection và báo bằng chứng không chứa credential. Lệnh này không thay thế kiểm thử Search seed hoặc toàn bộ đường schema. Fixture chỉ kiểm chứng adapter và logic đối chiếu cục bộ, chưa chứng minh partition, serialization hoặc khả năng kết nối Cosmos thực tế. Không coi readback fixture là Azure acceptance.

Các lệnh `ingest` và `verify` còn đối chiếu count toàn graph với readback partition; nếu có dữ liệu ngoài scope, lệnh dừng. Lệnh `ingest` kiểm tra trước và sau khi ghi, nhưng các truy vấn không tạo transaction hay bảo vệ trước writer chạy đồng thời. [Tài liệu Microsoft](https://learn.microsoft.com/en-us/azure/cosmos-db/gremlin/partitioning) mô tả partition theo vertex nguồn và lưu ý truy vấn cạnh ngược có thể fan-out. Format và count vẫn phải kiểm chứng trên dịch vụ thật.

`search-smoke` chỉ chạy khi owner đã cho phép truy cập Search, embedding và graph. Cần `AZURE_SEARCH_ENDPOINT`, `AZURE_SEARCH_INDEX`, `AZURE_OPENAI_ENDPOINT`, tùy chọn `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` và Azure CLI identity có quyền đọc index và gọi deployment embedding tương ứng với model/vector của index. Lệnh dùng một câu hỏi synthetic, một embedding call và hybrid Search, rồi báo seed, K-ID được chọn, dependency path và giới hạn. Seed phải được tìm thấy trong graph; dependency path chỉ báo những gì thực sự quan sát được, không cam kết Search chọn K060 hay chứng minh relevance. Đây là smoke, không phải development hoặc formal evaluation.

`live` chạy ingest, đối chiếu toàn bộ graph, kiểm traversal và chạy một Search smoke trong một client session; lệnh dùng một embedding input và không gọi chat. Nếu có lỗi, lệnh dừng; ingest có thể tiếp tục sau khi xử lý lỗi bằng cách chạy lại cùng lệnh với credential được cấp an toàn. Không chạy đồng thời nhiều tiến trình ingest.

Manifest và lockfile đã pin `gremlinpython==3.8.2` trong revision `2b53468`. Cấu hình thực nghiệm được khôi phục là Python 3.13.14, GraphSON V2 và text query có bindings; cài/import driver và test cấu hình client đã đạt trong virtualenv riêng. Đây không phải bảo đảm hỗ trợ của Microsoft và chưa chứng minh kết nối hay serialization với Cosmos thật. Manifest không được sửa trong assignment này. Cần quyền tạo graph, credential data-plane phù hợp và quyền Search/embedding cho kiểm thử synthetic; live acceptance phải đối chiếu từng label, endpoint, constraint, thuộc tính và truy vấn thực.

Kiểm tra resolver riêng với Python 3.13.14 cho `gremlinpython==3.4.13` chọn `aenum==2.2.6`, `isodate==0.7.2`, `six==1.17.0` và `tornado==5.1.1`. Thử cài vào virtualenv tạm thất bại khi build Tornado 5.1.1 với lỗi SSL module; vì vậy chưa xác nhận driver chạy được trong runtime này. Đây là bằng chứng build cục bộ, không khẳng định nguyên nhân gốc hay đề xuất tự đổi version/manifest.

Một virtualenv tạm với Python 3.11.15 đã cài và import được driver và serializer v2. Đây chỉ là kiểm tra import; dự án yêu cầu Python 3.13 nên kết quả không xác nhận compatibility runtime dự án hoặc kết nối Cosmos.
