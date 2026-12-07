# Hợp đồng dùng chung WP-00

Phiên bản contract: `1.0.0`, khai báo tại `app/contracts/__init__.py`. Các consumer nhập cùng mô hình từ `app/contracts/models.py`, protocol từ `app/contracts/ports.py` và mã hóa SQL từ `app/contracts/typed_values.py`; không sao chép hoặc tự đổi định dạng. Điều chỉnh contract qua coordinator và consumer, chạy lại contract tests trước tích hợp.

`RunContext` giữ request gốc, owner, target, lịch sử, profile snapshot và state JSON; cả `Engine.start` lẫn `Engine.resume` nhận cùng kiểu context. Profile không có trường secret. Các protocol là ranh giới dữ liệu, chưa hiện thực engine, kiểm soát truy cập HTTP, persistence, hay SQL safety. Những trách nhiệm đó thuộc WP tương ứng.

`QueryResult` lưu từng cell có type tag; codec hỗ trợ NULL, bool, int, float hữu hạn, Decimal hữu hạn, date, timestamp, text, array và object lồng nhau. Kiểu không hỗ trợ bị từ chối thay vì chuyển thành chuỗi. `row_count` là số dòng hiện có; `is_complete=false` báo dữ liệu chưa đầy đủ, không suy luận tổng số dòng. Thứ tự và dòng trùng được giữ. `ResultRecord` phân biệt candidate cuối, kết quả được chọn và kết quả được chuyển giao; `ResponseContent` mô tả nội dung chuyển giao. Nullable usage không đồng nghĩa bằng 0.

`GET /api/runs/{run_id}/evidence` yêu cầu cùng owner như các tuyến run; trả profile snapshot, engine/target, elapsed time, selected candidate/SQL/result ID và delivered result ID tách biệt. Các trường selected/delivered nullable khi chưa có kết quả, kể cả lỗi kỹ thuật. Profile runtime ghi fingerprint source/schema, mode, phiên bản và giới hạn không chứa credential; snapshot cũ có thể không có trường này. Fingerprint source bao gồm mã `app`, template, prompt, migration và lockfile, không bao gồm mã factory Gremlin bên ngoài hay trạng thái dịch vụ. Evidence công khai lọc trace theo danh sách trường cho phép: verdict và định danh validation/correction được giữ, nhưng request/response model, lý do và feedback nội bộ không xuất ra API. Knowledge đã truy xuất và provenance được ghi cho run mới; trace cũ có thể chỉ có ID. Chi tiết UI và cấu hình owner tại [hướng dẫn chạy](local-start.md).

Cài đặt cục bộ từ bản checkout sạch bằng `uv sync --locked`, smoke bằng `uv run --locked python -m app`, kiểm tra bằng `uv run --locked pytest -q` và `uv run --locked ruff check app tests`. Chỉ dùng fixture synthetic; kiểm chứng adapter thật, database, HTTP ownership và Azure thuộc các WP sau.


### Evidence bổ sung cho embedding và SQL

`Usage.embedding_input_items` ghi số input được gửi trong từng embedding request attempt, kể cả attempt lỗi và retry; `null` nghĩa là không biết, bao gồm các bản ghi lịch sử. Không suy diễn số phần tử lịch sử. `sql.execute` là span con của span engine, đo từ ngay trước đến ngay sau lời gọi executor; attributes chứa candidate ID và result ID, event `sql_execution` ghi outcome. Trạng thái span `error` phản ánh ngoại lệ; outcome SQL trả về được ghi trong event, kể cả `TIMEOUT`.

Các tổng hợp usage, thời lượng processing/clarification/queue và bảng giá thực tế chưa có trong thay đổi này; `estimated_cost` vẫn không xác định nếu không có cấu hình giá đã xác minh.
