# T3 — Admin execution trace: bàn giao T0

Frontend nhánh `product/t3-admin-evidence` dựa trên integration `1b945ae`. Renderer trace đã được tách dùng chung trong `wireframe-common.js`; User tiếp tục lấy evidence/usage qua endpoint owner hiện có. Admin Runs dùng `GET /api/admin/runs/{id}` hiện có và cùng template/renderer; không hiển thị JSON. Usage summary và Time breakdown dùng measurement trong response Admin. Khi chưa có evidence có cấu trúc, timeline thông báo unavailable, không giả lập sự kiện.

## Contract backend còn thiếu — cần T0

Tại `1b945ae`, `GET /api/admin/runs/{id}` chỉ trả `run`, `usage`, `attempts`, `durations`, `cost` và `evidence` metadata span. `evidence` không có events, parent IDs, model summaries, knowledge, graph, candidates hoặc outcome linkage; không thể dựng trace User từ nó. Frontend chờ thêm `execution_evidence` vào response này: object có cùng schema đã lọc của `GET /api/runs/{id}/evidence`, gồm `timeline`, `outcome_summary`, `spans` đã lọc, `usage`, `candidates`, selected/delivered IDs. Giữ nguyên các trường measurement hiện có.

T0 cần tạo projection từ evidence của đúng run, dùng cùng disclosure filter/catalog public và outcome projection như User, sau khi kiểm tra admin ACTIVE bằng cơ chế hiện hữu. Không gọi endpoint owner bằng cách giả principal; không xuất prompt, reasoning, credentials, provenance thô hoặc evaluator private. Thiếu evidence lịch sử trả danh sách rỗng/null theo contract, không tạo sự kiện. Cần test admin hợp lệ, user bị từ chối, owner isolation, historical và new trước tích hợp. Không có phiên T0 trực tiếp trong danh sách công cụ; báo cáo này là bàn giao để owner/coordinator chuyển tới T0.

## Kiểm chứng

Chrome headless dùng fixture API: Baseline và Proposed, new success/failed có `execution_evidence` giả lập, historical thiếu projection, outcome navigation, endpoint fixture từ chối user; User regression kiểm tra timeline, history, pagination và modal: đạt. `tests/product/t3/test_ui_routes.py`: 5 đạt, một cảnh báo TestClient. Node syntax, Ruff và `git diff --check` đạt. Kiểm thử Admin có cấu trúc dùng contract đề xuất, không chứng minh backend hiện tại đã hỗ trợ; cần T0 tích hợp backend và kiểm tra lại Chrome với evidence persist thực được phép. Không deploy.
