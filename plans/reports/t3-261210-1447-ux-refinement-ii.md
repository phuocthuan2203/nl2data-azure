# T3 — Bàn giao UX refinement II

Base frontend tích hợp `eb90ec0`; contract outcome T1 `517e005`, ghi trong `docs/t1-research-parity-handoff.md` của T1. Badge dùng `outcome_category`, giữ lifecycle khi chưa có outcome. Refused/failed có summary; chỉ hiển thị điều hướng khi `supporting_evidence` xác nhận terminal và span tồn tại. Nút mở chi tiết, highlight event khớp duy nhất và cuộn trong timeline; khi thiếu hoặc mơ hồ không gán nguyên nhân. Nếu backend chưa có summary, dùng trạng thái/lý do run đã cung cấp và không gắn component.

Mỗi retrieved/selected ID có mục riêng, kể cả khi catalog không trả nội dung; statement, source, rank, score và selection ghi rõ khi thiếu. Sidebar dùng offset API, tự tải thêm, loại trùng, có loading/retry và giữ phần đầu/cuối cố định. Không thay Usage summary, Time breakdown, model usage, results pagination, View all, login hay admin.

Chrome headless với API giả lập kiểm tra bốn outcome và lifecycle, terminal/recovered, điều hướng và vị trí cuộn trang, ba ID với một item có nội dung, history 45 mục, trùng, lỗi/retry, cùng các kiểm thử hồi quy pagination, modal, mobile và iframe: đạt. `tests/product/t3/test_ui_routes.py`: 5 đạt, một cảnh báo TestClient. Node syntax, Ruff và `git diff --check` đạt. Kiểm thử dùng fixture cục bộ; chưa kiểm backend T1 thực cùng frontend trong Chrome.

T0 tích hợp T1 `517e005` và commit T3, rồi chạy acceptance trên backend tích hợp và evidence thực được phép. Patch ba file UI so với `eb90ec0` đã qua `git apply --check`; không deploy.
