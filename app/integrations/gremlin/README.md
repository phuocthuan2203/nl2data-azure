# Graph projection và Cosmos Gremlin

`app.knowledge.graph.projection.project()` kiểm tra release qua projection WP-04 và tạo graph xác định, cùng target `financial` và version `i1-financial-v1`. Vertex dùng partition `/partition` có giá trị `financial:i1-financial-v1`; nội dung phức tạp được lưu JSON chuẩn trong thuộc tính `payload`. `CosmosGremlinGraph` nhận transport và scope; `DriverTransport` bọc client Gremlin do caller tạo, không tìm credential. `ingest` kiểm tra toàn bộ dữ liệu hiện hữu trong partition, từ chối thừa hoặc sai khác, chỉ thêm phần thiếu, rồi so sánh từng vertex, edge, endpoint và thuộc tính. Không xóa hoặc thay thế dữ liệu khác. Không chạy hai tiến trình ingest đồng thời vào cùng partition: thao tác kiểm tra và ghi không phải transaction.

Để tạo projection cục bộ:

```bash
uv run python -m app.integrations.gremlin.tool project > /tmp/financial-graph.json
```

Sau khi owner cho phép ghi vào graph đã chuẩn bị với partition key `/partition`, caller cung cấp module factory trả về client đã kết nối, cấu hình GraphSON v2 và quyền phù hợp; factory tự quản lý credential theo cơ chế được phép. Hai lệnh dưới đây kết nối tài nguyên thực; lệnh đầu ghi dữ liệu:

```bash
uv run python -m app.integrations.gremlin.tool ingest --client-factory my_client:create_client
uv run python -m app.integrations.gremlin.tool verify --client-factory my_client:create_client
```

Client được đóng sau khi chạy; không lưu credential trong file, log hoặc câu lệnh. Chạy `verify` sau ingest và khi kiểm tra lại. Fixture chỉ kiểm chứng adapter và logic đối chiếu cục bộ, chưa chứng minh driver, partition, serialization hoặc khả năng kết nối Cosmos thực tế. Không coi readback fixture là Azure acceptance.

Microsoft hiện đề xuất `gremlinpython==3.4.13` và GraphSON v2 cho Cosmos Gremlin ([compatibility](https://learn.microsoft.com/en-us/azure/cosmos-db/gremlin/support)); dependency manifest thuộc WP-00 và chưa được thay đổi. Cần chủ sở hữu manifest kiểm thử và pin dependency, kể cả compatibility với Python hiện tại, trước khi dùng live. Cần E4 và quyền/chi phí được owner xác nhận; live acceptance phải xác nhận số lượng theo label, endpoint, constraint và mọi thuộc tính, cùng truy vấn graph/search thực.

Kiểm tra resolver riêng với Python 3.13.14 cho `gremlinpython==3.4.13` chọn `aenum==2.2.6`, `isodate==0.7.2`, `six==1.17.0` và `tornado==5.1.1`. Thử cài vào virtualenv tạm thất bại khi build Tornado 5.1.1 với lỗi SSL module; vì vậy chưa xác nhận driver chạy được trong runtime này. Đây là bằng chứng build cục bộ, không khẳng định nguyên nhân gốc hay đề xuất tự đổi version/manifest.

Một virtualenv tạm với Python 3.11.15 đã cài và import được driver và serializer v2. Đây chỉ là kiểm tra import; dự án yêu cầu Python 3.13 nên kết quả không xác nhận compatibility runtime dự án hoặc kết nối Cosmos.
