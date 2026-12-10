# T3 — Bàn giao UI quản lý user

Đối chiếu backend T1 `231de42a436e8517e911c3355e2b2814b16945d2` và `docs/t1-user-management-refinement.md`. Status `DISABLED` hiển thị Suspended trong danh sách và chi tiết; form tài khoản cho phép đổi sang Active. Approve và Revoke access giữ nguyên. Settings hiển thị và chỉnh `concurrent_run_limit` số nguyên 1–5 qua API settings hiện có; giải thích New user credits chỉ áp dụng tài khoản tạo mới.

Chrome headless với API giả lập xác nhận pending/approve/revoke, suspended/reactivate, giá trị giới hạn 1–5, từ chối 6, lưu và tải lại giá trị, giữ các settings khác. `tests/product/t3/test_ui_routes.py`: 5 đạt, một cảnh báo TestClient. Node syntax, Ruff và `git diff --check` đạt. Chưa kiểm thử Chrome qua backend T1 và PostgreSQL tích hợp; T0 cần chạy gate tích hợp đó trước release. Không deploy.

Commit frontend dựa trên `product/t3-approval` và bao gồm phụ thuộc UI approval `15b0e85`. T0 tích hợp backend T1 và các commit UI theo thứ tự; không thay Usage summary, Time breakdown hoặc UX-01–14.
