# Persistence và Run Manager

WP-01 dùng Application PostgreSQL riêng với Financial database. Schema được quản lý bởi Alembic tại `migrations/`; trước khi áp dụng migration hoặc thay dữ liệu trên database thực, phải có backup theo quy trình vận hành. Dependency manifest và lockfile do WP-00/coordinator sở hữu: cần tích hợp và pin SQLAlchemy 2, Alembic và psycopg 3 trước khi dùng môi trường cài đặt chuẩn. Các kiểm thử WP-01 đã chạy cục bộ với SQLAlchemy 2.0.46, Alembic 1.18.4 và psycopg 3.3.2; đây là bằng chứng thử nghiệm, chưa phải quyết định pin dùng chung.

## Khởi tạo và tích hợp

- Tạo `AsyncEngine` SQLAlchemy với PostgreSQL psycopg và truyền vào `Store(engine)`. Chạy migration bằng Alembic `Config`: đặt `script_location` là `migrations`, `sqlalchemy.url` là URL Application DB và gọi `alembic.command.upgrade(config, "head")`. Không đưa URL có credential vào source, log hoặc Git.
- `Store` hiện thực `Persistence`: `save_run`, `save_message`, `save_span`, `save_result`, `save_usage`. `save_result(record, span_id=...)` liên kết span cùng run khi có; cập nhật cùng result ID bảo toàn run, candidate và span. `get_run`, `get_messages`, `get_result`, `get_result_reference`, `get_evidence` yêu cầu owner; `save_engine_state(run_id, state)` cho engine ghi JSON object trong PROCESSING trước khi trả clarification. Engine đọc snapshot đó từ `RunContext.engine_state_json` khi resume.
- Tạo `RunManager(store, engines, profiles)` bằng mapping tên engine tới `Engine` và tên profile tới `ExecutionProfile`. Gọi `await manager.open()` trước khi nhận request; gọi `await manager.close()` khi dừng. `start`, `poll`, `resume`, `result`, `evidence` theo `RunAPI`; `QueueFull`, `InvalidTransition`, `LookupError` cần được HTTP adapter ánh xạ phù hợp. `result_reference` được lưu và chỉ chấp nhận khi trỏ tới result đã chọn của cùng run; result được giao phải được đánh dấu delivered. `start` lưu run và request trước khi trả ID; `resume` ghi reply và chuyển trạng thái trong cùng transaction.
- Theo thiết kế I1, chạy **một application replica và một worker process**. Mặc định có 5 worker thực thi và hàng đợi tối đa 100 run; WAITING không chiếm worker. PostgreSQL advisory lock ngăn hai manager cùng mở bình thường; không dùng nó làm cơ chế fencing cho triển khai nhiều replica hoặc thay cho cấu hình đơn tiến trình. Mất kết nối giữ advisory lock cần được xử lý bằng giám sát và restart tiến trình ở lớp vận hành; chưa xác minh chuyển đổi mạng Azure.
- Khi restart, PROCESSING thành FAILED với lý do `interrupted`, QUEUED được xếp lại và WAITING được giữ. Khi worker gặp lỗi ngoài engine, manager ngừng nhận việc và yêu cầu restart để recovery; lỗi persistence không được báo thành thành công. Engine phải truyền `EngineResult` nhất quán, giữ reason/error khi FAILED, và không dùng REFUSE để che thất bại xử lý.

## Kiểm thử cục bộ

Cấp một PostgreSQL test **riêng**, database tên `wp01_test`; kiểm thử migration có downgrade và xóa các bảng do migration tạo. Sau khi cài dependencies kể trên cùng dependencies của dự án, đặt `WP01_TEST_DATABASE_URL` tới database đó và chạy `pytest -q`, sau đó `ruff check app tests migrations`. Nếu không đặt URL, các kiểm thử PostgreSQL sẽ bị skip; SQLite không phải bằng chứng acceptance. Không chạy kiểm thử này trên database dùng chung hoặc chứa dữ liệu thật.

Live PostgreSQL Azure, network, identity và tích hợp engine/recorder/HTTP thực thuộc các mốc tích hợp tương ứng; fixture và kiểm thử local không chứng minh các điều kiện đó.

Bằng chứng local tại nhánh WP-01: PostgreSQL 16, `pytest -q` đạt 12 test và Ruff không báo lỗi. Bộ test bao gồm so sánh schema sau migration với metadata, typed round-trip, liên kết evidence, owner, queue, timeout, năm worker, clarification, failure và restart. Kiểm thử chỉ dùng fixture tổng hợp.
