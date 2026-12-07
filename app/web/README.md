# WP-08: HTTP và giao diện nghiên cứu

`api_router` và `web_router` nhận cùng một `RunAPI` cùng dependency FastAPI trả `owner_id` đã được backend xác định. API phục vụ evaluator qua chính Run Manager; không đưa ground truth hoặc reply riêng của evaluator vào runtime. Các tuyến API dùng JSON theo `app.contracts.models`:

| Phương thức | Đường dẫn | Kết quả |
|---|---|---|
| POST | `/api/runs` | Tạo run, trả 202 và `RunView` |
| GET | `/api/runs/{run_id}` | Trạng thái, action đầu/cuối, response và lỗi |
| POST | `/api/runs/{run_id}/clarifications` | Gửi `{"reply": "..."}`, trả 202 |
| GET | `/api/runs/{run_id}/result` | Toàn bộ kết quả đã giao với ô dữ liệu có type tag |
| GET | `/api/runs/{run_id}/evidence` | Trace và usage được phép |

Run hoặc kết quả không thuộc owner trả 404; chuyển trạng thái không hợp lệ trả 409; hàng đợi đầy hoặc manager không sẵn sàng trả 503. Giao diện hiển thị 50 dòng mỗi trang, không cắt dữ liệu khỏi API; kết quả không đầy đủ được đánh dấu. HTMX và Bootstrap được tải từ CDN; nếu CDN không khả dụng, liên kết refresh vẫn cho phép cập nhật trạng thái thủ công.

Trang evidence trình bày `usage_summary` và `durations` từ API: invocation/attempt, embedding items, lỗi/retry, token tổng và phần đã ghi khi tổng thiếu, processing/wait/queue và elapsed. Token chat dùng lại cùng phép tổng hợp cho các record chat; cached là một phần của input. SQL hiển thị từng span, không cộng duration. Cost chỉ là ước tính khi có pricing và đủ số đo, không phải chi phí hóa đơn; `unknown` khác 0. Run cũ thiếu dữ liệu vẫn đọc được, run đang chờ hiển thị thời lượng tích lũy tới lúc đọc. Chi tiết và giới hạn đo tại [contract](../../docs/01-shared-contracts.md).

## Demo cục bộ

Chỉ dùng database PostgreSQL **riêng, không chứa dữ liệu thật**. Cần Python 3.13, Docker, `uv` và kết nối để cài package và tải tài nguyên CDN. Ví dụ dưới dùng môi trường tạm; không sửa manifest hoặc lockfile chung:

```sh
uv venv /tmp/wp08-demo-venv --python 3.13
uv pip install --python /tmp/wp08-demo-venv/bin/python -e . fastapi jinja2 python-multipart uvicorn
docker run -d --rm --name wp08-demo-postgres -e POSTGRES_HOST_AUTH_METHOD=trust -e POSTGRES_DB=wp08_demo -p 127.0.0.1:55478:5432 postgres:16
export WP08_DEMO_DATABASE_URL='postgresql+psycopg://postgres@127.0.0.1:55478/wp08_demo'
/tmp/wp08-demo-venv/bin/python -c 'import os; from alembic import command; from alembic.config import Config; c=Config(); c.set_main_option("script_location", "migrations"); c.set_main_option("sqlalchemy.url", os.environ["WP08_DEMO_DATABASE_URL"]); command.upgrade(c, "head")'
/tmp/wp08-demo-venv/bin/uvicorn app.web.demo:create_demo_app --factory --host 127.0.0.1 --port 18708
```

Đợi PostgreSQL sẵn sàng trước migration; nếu port hoặc tên container đang được sử dụng, kiểm tra chủ sở hữu trước khi chạy. Mở `http://127.0.0.1:18708/`. Fixture chỉ tạo dữ liệu tổng hợp: nhập `clarify` để làm rõ, `refuse` để từ chối, `fail` để tạo lỗi, `slow` để xem polling; câu hỏi khác trả 105 dòng. Dừng uvicorn bằng Ctrl-C, sau đó chạy `docker stop wp08-demo-postgres` để dọn container demo. Đây là cấu hình tin cậy cục bộ, không đưa ra mạng công cộng.

Kiểm thử tích hợp dùng database riêng tên `wp08_test`; test chạy migration và downgrade nên không được trỏ tới database có dữ liệu cần giữ. Cài thêm `pytest` và `httpx`, đặt `WP08_TEST_DATABASE_URL` tới database riêng rồi chạy `pytest -q tests/web`.

## Yêu cầu tích hợp WP-10

- Pin FastAPI, Jinja2, python-multipart, uvicorn và dependency test phù hợp vào manifest/lock chung; demo đã được thử với FastAPI 0.165.2, Jinja2 3.1.6, python-multipart 0.0.34 và uvicorn 0.55.0. WP-10 xác minh compatibility trước khi pin.
- Tạo `Store`, cấu hình engine/profile/target thật và một `RunManager`; chạy migration Application DB theo quy trình vận hành, gọi `open()` và `close()` trong lifespan, chạy một replica và một worker process. Include cả hai router với cùng manager và dependency owner; không sử dụng `create_demo_app` cho runtime thật. Các engine phải hiện thực `Engine.start/resume` và lưu selected/delivered result, trace, usage qua persistence chung trước khi trả reference.
- Development chỉ dùng owner mặc định trong môi trường tin cậy không công khai. Production cần dependency lấy owner từ danh tính được xác thực và chính sách cấp quyền evaluator, bảo vệ form theo cơ chế xác thực/deployment được chọn, cùng kiểm thử tích hợp; không nhận owner do client tự khai. Đảm bảo CDN hoặc cung cấp assets tương đương theo chính sách triển khai.
- Kiểm chứng end-to-end với Baseline và Proposed thật, truy xuất thật, PostgreSQL và Azure theo quyền được cấp; fixture không chứng minh live integration, dữ liệu Financial thật, isolation evaluator hoặc production authentication.
