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

Mở `http://127.0.0.1:18710/`. Mỗi invocation có tối đa một attempt, không retry SDK; request thật có thể phát sinh chi phí. Trước khi tái sử dụng database có dữ liệu, backup có thể khôi phục và chạy migration theo quy trình đã duyệt. Kiểm thử hai engine không cần Azure dùng fixture Search/model/graph transport và PostgreSQL riêng trong `tests/integration/test_full_system.py`; đây không phải xác minh Azure live.
