# Hợp đồng dùng chung WP-00

Phiên bản contract: `1.0.0`, khai báo tại `app/contracts/__init__.py`. Các consumer nhập cùng mô hình từ `app/contracts/models.py`, protocol từ `app/contracts/ports.py` và mã hóa SQL từ `app/contracts/typed_values.py`; không sao chép hoặc tự đổi định dạng. Điều chỉnh contract qua coordinator và consumer, chạy lại contract tests trước tích hợp.

`RunContext` giữ request gốc, owner, target, lịch sử, profile snapshot và state JSON; cả `Engine.start` lẫn `Engine.resume` nhận cùng kiểu context. Profile không có trường secret. Các protocol là ranh giới dữ liệu, chưa hiện thực engine, kiểm soát truy cập HTTP, persistence, hay SQL safety. Những trách nhiệm đó thuộc WP tương ứng.

`QueryResult` lưu từng cell có type tag; codec hỗ trợ NULL, bool, int, float hữu hạn, Decimal hữu hạn, date, timestamp, text, array và object lồng nhau. Kiểu không hỗ trợ bị từ chối thay vì chuyển thành chuỗi. `row_count` là số dòng hiện có; `is_complete=false` báo dữ liệu chưa đầy đủ, không suy luận tổng số dòng. Thứ tự và dòng trùng được giữ. `ResultRecord` phân biệt candidate cuối, kết quả được chọn và kết quả được chuyển giao; `ResponseContent` mô tả nội dung chuyển giao. Nullable usage không đồng nghĩa bằng 0.

`GET /api/runs/{run_id}/evidence` yêu cầu cùng owner như các tuyến run; trả profile snapshot, engine/target, elapsed time, selected candidate/SQL/result ID và delivered result ID tách biệt. Các trường selected/delivered nullable khi chưa có kết quả, kể cả lỗi kỹ thuật. Profile runtime ghi fingerprint source/schema, mode, phiên bản và giới hạn không chứa credential; snapshot cũ có thể không có trường này. Fingerprint source bao gồm mã `app`, template, prompt, migration và lockfile, không bao gồm mã factory Gremlin bên ngoài hay trạng thái dịch vụ. Evidence công khai lọc trace theo danh sách trường cho phép: verdict và định danh validation/correction được giữ, nhưng request/response model, lý do và feedback nội bộ không xuất ra API. Knowledge đã truy xuất và provenance được ghi cho run mới; trace cũ có thể chỉ có ID. Chi tiết UI và cấu hình owner tại [hướng dẫn chạy](local-start.md).

Cài đặt cục bộ từ bản checkout sạch bằng `uv sync --locked`, smoke bằng `uv run --locked python -m app`, kiểm tra bằng `uv run --locked pytest -q` và `uv run --locked ruff check app tests`. Chỉ dùng fixture synthetic; kiểm chứng adapter thật, database, HTTP ownership và Azure thuộc các WP sau.

## DEC-01 — Ngân sách business knowledge dùng chung

Baseline và Proposed dùng cùng serializer và tokenizer runtime cho danh sách `KnowledgeItem` thực sự đưa vào model, tối đa 4.000 token. Payload giữ content, rank, score, provenance và relationships; khử trùng lặp theo K-ID, từ chối nội dung trùng mâu thuẫn. Schema, câu hỏi, lịch sử, queries và limits không thuộc ngân sách knowledge; diagnostics vẫn được giữ trong retrieval/evidence. Đếm toàn bộ JSON danh sách sau serialize, không cộng chi phí từng item riêng lẻ. Baseline vẫn dùng Search, không duyệt graph.
