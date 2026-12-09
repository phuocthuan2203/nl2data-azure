# T2 — Kiểm chứng retrieval offline

Base `116c2cf17fe14a9b3f66e047a8ca0dbf5c3fa9c7`, nhánh `post-r3/T2`. Assignment được cung cấp trong phiên; không có `.agent/assignment.md` hoặc checkpoint tại worktree. Không truy cập benchmark, evaluator, provider hay Azure.

## Kết quả

F02: kiểm chứng offline đạt trong phạm vi test. Không tái hiện lỗi cần sửa production; giữ nguyên semantics. F09: corpus giả lập orchard có ba fact liên quan (quy tắc loại đơn hủy, quan hệ khóa `grower_id`, quy tắc thuế) và một distractor. Với giới hạn ba item, ranking chọn RULE, dependency JOIN và TAX; NOISE bị loại vì item budget. Chạy lặp cho kết quả giống nhau; planner nhận đủ ID, nội dung, quan hệ dependency và provenance. Đây là đánh giá trên một corpus và thứ tự Search giả lập, không đo chất lượng Azure Search hoặc xác nhận SQL đúng. Quan hệ schema trong corpus được biểu diễn bằng fact JOIN và schema text tại planner, không kiểm chứng traversal FK bằng corpus này; test graph hiện có kiểm tra FK traversal riêng.

| Điều kiện | Bằng chứng |
|---|---|
| Tối đa bốn search đồng thời; gộp xác định và giữ coverage | `test_search_concurrency.py`: 4 lane, hai retrieval dùng chung semaphore, so sánh kết quả tuần tự/song song; `test_t2_offline.py`: fixture độc lập, dependency và ranking. |
| Retry transient tối đa hai, permanent một | `test_transport_concurrency.py` và `test_t2_offline.py`: fault injection, exhaustion, phân loại HTTP, số lần thử và evidence. |
| Deadline và cleanup | Deadline context truyền tới các lane và giới hạn timeout transport; hết deadline không gọi transport; cancellation dọn sibling tasks. Blocking thread giữ slot tới khi hoàn tất; test xác nhận không vượt bốn. |
| Empty và failure | Search trả rỗng thành công tạo `no_seed`; graph lỗi ném exception, không giả thành empty. Search failure hủy sibling và không trả partial result. |
| Graph hoạt động và dependency lỗi | Graph fixture trả closure hợp lệ; missing/mismatched dependency bị ghi thiếu và không chọn seed; graph exception được truyền ra. |
| Planner boundary | Planner fake nhận ba fact đã chọn; ID và provenance vẫn nhận diện được. Không kiểm chứng planner tuân thủ fact trong SQL. |

Lệnh chạy bằng Python 3.13 và dependencies hiện có ở chế độ đọc, `PYTHONDONTWRITEBYTECODE=1`, `PYTHONPATH=$PWD`, `pytest -p no:cacheprovider -q` trên `tests/knowledge/test_t2_offline.py`, `tests/knowledge/test_search_concurrency.py`, `tests/search/test_transport_concurrency.py`, `tests/knowledge/test_graph_retrieval.py`, `tests/knowledge/test_context_selection.py`, `tests/search/test_search.py`, `tests/proposed/test_core.py`: **71 passed, 3 skipped**, một cảnh báo deprecation dependency. Các test PostgreSQL/điều kiện live bị skip không phải bằng chứng live. Lần gọi `pytest` mặc định ban đầu không thu thập được do sai Python/dependencies; không sửa shared environment.

## Phụ thuộc và giới hạn

- T0: Run Manager đặt `run_deadline` theo profile; evaluation profile cấu hình 120 giây. Transport dựa vào caller để hủy khi chờ semaphore và sau khi chạy thread; thread đồng bộ không thể bị hủy tức thời, slot được giữ đến khi thread kết thúc. Phối hợp tích hợp để giữ contract deadline và cancellation; chưa trao đổi trực tiếp trong phiên này.
- T3: planner nhận `knowledge.items` gồm identity, content, relationships và provenance; selected evidence không bảo đảm yêu cầu được chuyển thành SQL. Phối hợp tích hợp để kiểm tra downstream requirements và grounding; chưa trao đổi trực tiếp trong phiên này.
- Không có live validation, độ tin cậy dịch vụ thực hoặc bằng chứng benchmark. Không sửa index, nội dung knowledge, shared dependencies, planner hoặc tài nguyên Azure.
