# Hợp đồng dùng chung WP-00

Phiên bản contract: `1.0.0`, khai báo tại `app/contracts/__init__.py`. Các consumer nhập cùng mô hình từ `app/contracts/models.py`, protocol từ `app/contracts/ports.py` và mã hóa SQL từ `app/contracts/typed_values.py`; không sao chép hoặc tự đổi định dạng. Điều chỉnh contract qua coordinator và consumer, chạy lại contract tests trước tích hợp.

`RunContext` giữ request gốc, owner, target, lịch sử, profile snapshot và state JSON; cả `Engine.start` lẫn `Engine.resume` nhận cùng kiểu context. Profile không có trường secret. Các protocol là ranh giới dữ liệu, chưa hiện thực engine, kiểm soát truy cập HTTP, persistence, hay SQL safety. Những trách nhiệm đó thuộc WP tương ứng.

`QueryResult` lưu từng cell có type tag; codec hỗ trợ NULL, bool, int, float hữu hạn, Decimal hữu hạn, date, timestamp, text, array và object lồng nhau. Kiểu không hỗ trợ bị từ chối thay vì chuyển thành chuỗi. `row_count` là số dòng hiện có; `is_complete=false` báo dữ liệu chưa đầy đủ, không suy luận tổng số dòng. Thứ tự và dòng trùng được giữ. `ResultRecord` phân biệt candidate cuối, kết quả được chọn và kết quả được chuyển giao; `ResponseContent` mô tả nội dung chuyển giao. Nullable usage không đồng nghĩa bằng 0.

Cài đặt cục bộ từ bản checkout sạch bằng `uv sync --locked`, smoke bằng `uv run --locked python -m app`, kiểm tra bằng `uv run --locked pytest -q` và `uv run --locked ruff check app tests`. Chỉ dùng fixture synthetic; kiểm chứng adapter thật, database, HTTP ownership và Azure thuộc các WP sau.
