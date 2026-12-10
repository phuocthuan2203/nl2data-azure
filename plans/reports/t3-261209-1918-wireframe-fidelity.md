# T3 — đối chiếu implementation với wireframe

Ba file tham chiếu lấy nguyên trạng từ commit `018d3e066eb169fbf7a504e95f30176dd33561b9`; không sửa file tham chiếu. Template Login, User và Admin dùng trực tiếp CSS và shell của ba wireframe. Test `test_wireframe_styles_match_approved_references` đối chiếu nguyên văn ba khối CSS.

## Bằng chứng hình ảnh

Bảy ảnh ghép trong `/tmp/t3-fidelity/`, mỗi cặp bên trái là wireframe, bên phải là implementation: `login-comparison.png`, `user-comparison.png`, `overview-comparison.png`, `users-comparison.png`, `runs-comparison.png`, `usage-comparison.png`, `settings-comparison.png`. Cùng Chrome, viewport 1440×900 và device scale 1; implementation dùng backend disposable và identity synthetic. Đây là bằng chứng review, chưa phải phê duyệt của owner.

Khác biệt có chủ ý: login không đưa số liệu minh họa vào production và bỏ bộ chọn role preview; role do backend xác định. Review local có banner synthetic. Số lượng session, engine, dữ liệu bảng, status và chi phí khác theo backend. Overview gọi trạng thái dependency là quan sát có timestamp, không khẳng định health live. API `/api/admin/runs` không trả câu hỏi hoặc tên user, nên bảng hiển thị thời điểm và user ID; filter nâng cao nằm trong phần thu gọn vì backend không hỗ trợ search theo câu hỏi. Settings hiển thị cấu hình thực và mở dialog để sửa thay cho ví dụ read-only. Các khác biệt này cần owner review; không tuyên bố giống pixel.

## Kiểm chứng

- Browser synthetic: submission, trừ một credit, clarification miễn phí, pagination 105 dòng kết quả, trace và cost; refusal và failure. Năm màn hình Admin tải; thử role đổi và đổi lại, cộng/trừ credit, lưu settings qua dialog.
- Test UI và lifecycle với PostgreSQL disposable sau backup: 4 passed. Pytest regression khác: 16 passed, 1 skipped (test PostgreSQL riêng), một cảnh báo deprecation TestClient. Test PostgreSQL tương ứng đã chạy đạt ở phiên trước; chưa chạy lại trong phiên này. Ruff, cú pháp JavaScript và `git diff --check` đạt.
- Chưa chạy lại toàn bộ ma trận browser acceptance sau khi thay templates; live Google Easy Auth, CSRF/ingress, mobile và accessibility chuyên sâu cần xác minh tại composition. Không thay đổi backend, engine, evaluator hay Azure.

## Integration

T0 mount `app.product.ui.routes.router` vào product composition và xác minh Easy Auth, request protection và CSP. Router mới thêm `/product/user`, `/product/admin` và bốn asset wireframe. Trang điều hướng theo persisted role từ `/api/me`; API vẫn chịu trách nhiệm authorization. Server review local vẫn trên port 8098 với harness synthetic đã ghi trong báo cáo acceptance trước.
