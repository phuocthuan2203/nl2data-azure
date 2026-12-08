# Chạy runtime cục bộ

Chỉ dùng trên máy tin cậy, bind loopback, một process; owner mặc định `local-development` không phải xác thực production. Cần Docker, image `postgres:14.12`, image Financial đã pin, Python 3.13, `uv`, và Azure CLI đã đăng nhập identity được phép gọi deployment hiện hữu. Không đưa credential vào lệnh hay log. Chuẩn bị Financial bằng [restore-local](../tools/financial/README.md) hoặc dùng container snapshot đã xác minh; ví dụ dưới dùng container `nl2data-wp03-financial` đã có. Không sửa container của worker khác.

Tạo Application DB riêng, backup database rỗng trước migration; chọn tên và port chưa sử dụng:

```bash
uv sync --locked
docker run --pull=never -d --name nl2data-local-app-db -e POSTGRES_HOST_AUTH_METHOD=trust -e POSTGRES_DB=nl2data_app -p 127.0.0.1:55479:5432 postgres:14.12
docker exec nl2data-local-app-db pg_isready -U postgres
docker exec nl2data-local-app-db pg_dump -U postgres -Fc -f /tmp/nl2data-app-before-migration.dump nl2data_app
export NL2DATA_APP_DATABASE_URL='postgresql+psycopg://postgres@127.0.0.1:55479/nl2data_app'
uv run python -c 'import os; from alembic import command; from alembic.config import Config; c=Config(); c.set_main_option("script_location","migrations"); c.set_main_option("sqlalchemy.url",os.environ["NL2DATA_APP_DATABASE_URL"]); command.upgrade(c,"head")'
```

Nếu `pg_isready` chưa thành công, đợi server sẵn sàng rồi chạy lại từ bước kiểm tra. Dừng nếu backup hoặc migration thất bại. Backup nằm trong container, không phải backup bền vững; nếu cần lưu dữ liệu, chuyển backup vào nơi lưu được bảo vệ trước khi xóa container.

Lấy port Financial từ `docker port nl2data-wp03-financial 5432/tcp`, thay `<PORT>` dưới đây bằng port đó; role `financial_runtime` chỉ đọc. `schema-only` chủ động bỏ business knowledge và chỉ phù hợp câu hỏi dùng schema; không đại diện hybrid retrieval. Với Search thật, đặt mode `hybrid`, `AZURE_SEARCH_ENDPOINT` và `AZURE_SEARCH_INDEX` sau khi index và quyền sẵn sàng.

```bash
export NL2DATA_FINANCIAL_CONNINFO='host=127.0.0.1 port=<PORT> dbname=financial user=financial_runtime'
export NL2DATA_SEARCH_MODE=schema-only
export AZURE_OPENAI_ENDPOINT='https://azure-experiment-ai.openai.azure.com'
uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port 18710
```

Mặc định chỉ đăng ký Baseline với profile `interactive`. Để chạy cả Baseline và Proposed với graph projection trong bộ nhớ, bật riêng cấu hình dưới đây sau khi Search hybrid và quyền model/search đã sẵn sàng:

```bash
export NL2DATA_SEARCH_MODE=hybrid
export NL2DATA_GRAPH_MODE=fixture
export AZURE_SEARCH_ENDPOINT='<SEARCH_ENDPOINT>'
export AZURE_SEARCH_INDEX='<SEARCH_INDEX>'
uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port 18710
```

Cấu hình này dùng Search hybrid thực nhưng **graph fixture cục bộ**, không phải Cosmos Gremlin và không phải profile sẵn sàng nghiên cứu; UI/API dùng profile `local-graph-fixture`, cho phép tối đa hai correction. Profile ghi fingerprint của tập prompt hai engine; evidence từng model call vẫn ghi version prompt cụ thể. Không bật graph fixture cùng `schema-only`, vì Proposed cần Search để chọn seed. Đặt `NL2DATA_GRAPH_MODE=disabled` hoặc bỏ biến này để trở về Baseline.

Mở `http://127.0.0.1:18710/`. Mỗi invocation có tối đa hai attempt theo deadline của run, SDK retry tắt; request thật có thể phát sinh chi phí. Trước khi tái sử dụng database có dữ liệu, backup có thể khôi phục và chạy migration theo quy trình đã duyệt. Kiểm thử hai engine không cần Azure dùng fixture Search/model/graph transport và PostgreSQL riêng trong `tests/integration/test_full_system.py`; đây không phải xác minh Azure live.

## Cấu hình owner acceptance với Search và Cosmos

Hai revision Baseline và graph đã tích hợp; bằng chứng live riêng lẻ tại [Baseline](../plans/reports/live-261207-1922-baseline-final-fix.md) và [graph](../plans/reports/live-261207-1937-wp06-owner-handoff.md). Chưa có bằng chứng Proposed end-to-end qua UI. Owner cần Azure CLI identity đã đăng nhập và được phép dùng deployment và index hiện hữu. Tại thời điểm bàn giao, Application DB `nl2data-wp05-live-app-db` chạy tại `127.0.0.1:55489`, migration `0002_result_reference`; Financial `nl2data-wp03-financial` chạy tại `127.0.0.1:32771`, role `financial_runtime` read-only và có 4.500 account. Không chạy migration kiểm thử trên Application DB này.

Từ thư mục gốc repository, chạy lệnh dưới trong terminal tin cậy. Owner nhập Gremlin key vào prompt không hiển thị; biến chỉ tồn tại trong subshell và process ứng dụng. Không bật shell tracing. Nếu port hoặc container đã thay đổi, kiểm tra và cập nhật địa chỉ tương ứng trước khi chạy.

```bash
uv sync --locked
docker port nl2data-wp05-live-app-db 5432/tcp
docker port nl2data-wp03-financial 5432/tcp
(
  export NL2DATA_APP_DATABASE_URL='postgresql+psycopg://postgres@127.0.0.1:55489/nl2data_app'
  export NL2DATA_FINANCIAL_CONNINFO='host=127.0.0.1 port=32771 dbname=financial user=financial_runtime'
  export NL2DATA_SEARCH_MODE=hybrid NL2DATA_GRAPH_MODE=cosmos
  export NL2DATA_GREMLIN_CLIENT_FACTORY='app.integrations.gremlin.client:create_client'
  export COSMOS_GREMLIN_ACCOUNT='azure-experiment-gremlin'
  export COSMOS_GREMLIN_DATABASE='nl2data' COSMOS_GREMLIN_GRAPH='nl2data-financial'
  export AZURE_SEARCH_ENDPOINT='https://azure-experiment-search.search.windows.net'
  export AZURE_SEARCH_INDEX='nl2data-financial-v1'
  export AZURE_OPENAI_ENDPOINT='https://azure-experiment-ai.cognitiveservices.azure.com'
  read -r -s -p 'Cosmos Gremlin key: ' COSMOS_GREMLIN_KEY
  printf '\n'
  export COSMOS_GREMLIN_KEY
  exec uv run --locked uvicorn app.main:create_app --factory --host 127.0.0.1 --port 18710
)
```

Mở `http://127.0.0.1:18710/`, chọn target `financial`, profile `owner-live`, lần lượt chọn `baseline` và `proposed` với câu hỏi synthetic “How many accounts are in the database?”. Kiểm tra trạng thái, kết quả, SQL và trang trace/usage; với Proposed kiểm tra thêm retrieval graph và validation/correction nếu có. Giá trị 4.500 đã được đối chiếu read-only, nhưng kết quả từng engine phải được owner kiểm chứng. Kết thúc process bằng Ctrl+C.

Profile `evaluation` cũng được đăng ký cho cả hai engine: tối đa một clarification và hai correction Proposed; `owner-live` giữ nguyên. Handoff và giới hạn hiện hành cho evaluator nằm tại [contract](01-shared-contracts.md#handoff-http-cho-evaluator-e0). Để chuyển process đang chạy sang revision mới, owner dừng process đó bằng Ctrl+C và chạy lại chính lệnh owner acceptance ở trên từ checkout đã xác minh, không tạo lại database hay chạy migration. Đối chiếu fingerprint trong evidence sau restart; HTTP 200 không chứng minh revision.

Ngân sách toàn bộ smoke là tối đa 15 chat calls và 10 embedding inputs, kể cả lỗi và retry. Mỗi invocation model có tối đa hai attempt, và một run Proposed có thể gọi model/retrieval nhiều lần; giới hạn tổng smoke không được runtime tự thực thi. Owner theo dõi usage sau từng run và dừng trước khi vượt ngân sách, không tự chạy lại khi lỗi hoặc khi không thể xác định số đã dùng. Usage/cost chưa biết không được giả định bằng không. Không chạy ingestion hay evaluation trong bước này.

Nếu thiếu cấu hình graph/Search, runtime báo lỗi thay vì tự chuyển sang fixture. Driver Cosmos là compatibility đã thử nghiệm; giới hạn `coverage_unverified` vẫn áp dụng và smoke riêng lẻ không thay thế acceptance WP-06 đầy đủ.
