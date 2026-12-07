---
title: "WP-06: chuẩn bị Gremlin live"
summary: "Tích hợp revision engineering và cấu hình driver; live chờ owner."
---

Branch fast-forward từ `d904079` đến `5fcf9a2`. Factory client giới hạn vào graph dự kiến `nl2data-financial`, dùng GraphSON V2, text query và bindings; graph `knowledge` không được factory chấp nhận. Tên graph và thao tác tạo vẫn cần owner phê duyệt. Credential chỉ được cấp lúc chạy qua cơ chế owner chọn.

Python 3.13.14 cài và import `gremlinpython==3.8.2` trong virtualenv riêng; test factory với driver thật đạt. Bộ fixture graph, Gremlin và Search: 32 passed, 1 skipped khi manifest chưa có driver; Ruff đạt. Chuyển T4 pin driver 3.8.2 và cập nhật lockfile. Đây là compatibility cục bộ, không phải bảo đảm hỗ trợ vendor hoặc bằng chứng Azure.

Driver thật cũng được kiểm qua wire giả lập: request có MIME GraphSON V2, text query và bindings tách riêng; `DriverTransport` thu đủ kết quả từ response 206 rồi 200. Hai test client/transport đạt trong virtualenv driver riêng. Wire giả lập không kiểm tra TLS, xác thực, ngữ nghĩa Gremlin hay response thực của Cosmos.

Lệnh `traversal` chuẩn bị kiểm chứng bounded read cho K060 → K012 → K002 và so sánh vertex cùng toàn bộ dependency với canonical. Fixture chứng minh lệnh phát hiện role bị thay đổi; bộ graph/Search đạt 33 passed, 2 skipped. Chưa chạy lệnh này trên Azure và chưa có kiểm chứng Search seed live.

Lệnh `search-smoke` chuẩn bị hybrid Search và embedding qua Azure CLI identity, nối seed tới Gremlin traversal với một câu hỏi synthetic; báo seed, K-ID, dependency path và giới hạn quan sát được. Fixture kiểm chuỗi dependency và trường hợp không có seed; bộ graph/Search đạt 34 passed, 2 skipped, Ruff đạt. Chưa gọi Search, embedding hoặc Gremlin live; lệnh không đánh giá relevance.

Đã bổ sung count toàn graph trước/sau ingest và khi verify để phát hiện partition khác, thay vì suy số lượng toàn graph từ readback một partition. Fixture kiểm dữ liệu ngoài scope và không ghi thêm; 35 passed, 2 skipped, Ruff đạt. Count và format edge vẫn cần kiểm tra live; các phép kiểm không phải transaction.

Kiểm metadata chỉ đọc: Azure CLI có account `Enabled`; Cosmos account `azure-experiment-gremlin` đặt consistency `Session`, local authentication chưa bị vô hiệu hóa. Database `nl2data` liệt kê một graph `knowledge` với partition `/pk`; chưa có graph riêng `nl2data-financial`. Các biến cấu hình Gremlin, Search và embedding cho công cụ đều chưa được đặt trong môi trường phiên này. Chỉ kiểm tra tên và trạng thái biến, không đọc key/token. Metadata không chứng minh quyền data-plane, connectivity hoặc read-your-writes; cần kiểm sau khi owner cấp quyền và cho phép thao tác.

Metadata database ghi throughput provisioned 400 RU/s. Azure CLI hướng dẫn bỏ `--throughput` khi dùng shared throughput của database, trừ khi muốn dedicated throughput. Lệnh tạo dự kiến bên dưới **chưa chạy**, cần owner cho phép; vẫn phát sinh sử dụng tài nguyên chia sẻ và lưu trữ, không suy ra tổng chi phí bằng không:

```bash
az cosmosdb gremlin graph create --resource-group rg-azure-experiment --account-name azure-experiment-gremlin --database-name nl2data --name nl2data-financial --partition-key-path /partition
```

Runtime ứng dụng tích hợp hiện chỉ nhận `NL2DATA_GRAPH_MODE=fixture` hoặc `disabled`; chưa nối client Cosmos vào profile ứng dụng. Việc nối profile chung và kiểm thử tích hợp ứng dụng cần coordinator WP-10 xử lý; adapter và smoke độc lập không chứng minh runtime ứng dụng đã dùng graph thật.

Cập nhật đối chiếu `develop` tại `2b53468`: `e045ef0` đã pin `gremlinpython==3.8.2`, `559f475` đã thêm mode `cosmos` qua client factory. Nhánh WP-06 này chưa được tích hợp vào `develop`; factory `app.integrations.gremlin.client:create_client`, các lệnh live và sửa lifecycle trên nhánh này vẫn cần coordinator tích hợp và kiểm thử chung. Mode mới chưa chứng minh kết nối live.

`develop:app/main.py` hiện gọi `graph_client.close()` đồng bộ trong async lifespan. Kiểm thử driver thực trên nhánh này đã tái hiện `RuntimeError` với cách đóng tương tự; coordinator cần chuyển close sang worker thread và kiểm thử lifecycle ứng dụng với driver thật, không chỉ client fixture.

Kiểm thử loopback với driver 3.8.2, WebSocket thật và credential synthetic phát hiện `client.close()` đồng bộ trong event loop gây `RuntimeError`. Công cụ chuyển thao tác đóng sang worker thread; test lifecycle và ba test driver đạt. Bộ graph/Search trong môi trường dự án đạt 36 passed, 3 skipped; test driver chạy riêng vì dependency chưa có trong manifest. Loopback không kiểm TLS hoặc Azure thực.

Chạy lại toàn bộ suite với driver 3.8.2 nạp tạm bằng `uv run --with`, cùng dependency dự án và Python 3.13: 80 passed, 31 skipped, hai cảnh báo deprecation; Ruff đạt. Không sửa manifest/lockfile; các test bỏ qua và live acceptance chưa được chứng minh bằng kết quả này.

Chưa tạo graph hay chạy live. Cần owner cho phép tạo graph riêng với partition `/partition`, ingest và readback, cấp credential data-plane và quyền Search/embedding cho truy vấn synthetic. Chưa có counts, traversal hoặc Search live để báo cáo.

## Tiến triển sau phê duyệt owner

Owner cho phép tạo graph riêng và chỉ dùng throughput chia sẻ. Account có free tier, một region, backup `Periodic` mỗi 240 phút và retention 8 giờ; database có 400 RU/s. Azure CLI không gửi throughput riêng khi bỏ tùy chọn đó. Đã tạo `nl2data-financial` với `/partition`; metadata vẫn liệt kê `knowledge` với `/pk`, database vẫn 400 RU/s và truy vấn throughput riêng của graph mới trả `NotFound`. Điều này phù hợp graph dùng shared throughput; chưa chứng minh backup cụ thể hoặc dữ liệu graph cũ bằng readback. [Free tier](https://learn.microsoft.com/en-us/azure/cosmos-db/free-tier) bao gồm 1000 RU/s và 25 GB, mức vượt giới hạn có thể phát sinh chi phí.

Một truy vấn Search hybrid synthetic thực đã trả seed `K060`, `K076`, `K077`; đã dùng một embedding input, không gọi chat. Chưa có credential Gremlin trong môi trường và không tìm thấy Key Vault trong subscription; chưa ingest hay có readback/traversal graph thực. Tích hợp `2b53468`, sửa close client trong async lifespan, kiểm thử toàn bộ đường live qua fixture. Không đổi Privacy Block.
