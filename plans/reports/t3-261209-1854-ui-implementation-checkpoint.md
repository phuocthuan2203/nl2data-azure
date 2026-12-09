# T3 — checkpoint triển khai UI

Trạng thái: **chưa hoàn thành, chưa sẵn sàng tích hợp production**. Các wireframe đã duyệt đã được lưu, nhánh tích hợp tại `29c3352ab962d4530b3e926c39caca6ac8296bcc` đã được hợp nhất vào `product/t3`. Không chỉnh các worktree khác.

## Phần đã triển khai

Router độc lập `app.product.ui.routes:router`, template Jinja và CSS/JS trong ownership T3. Trang đăng nhập dùng `/.auth/login/google`, đăng xuất `/.auth/logout`; `/api/me` quyết định workspace. User dùng engine/profile, admission và idempotency key, history, polling, clarification, result, evidence và usage. Admin có overview, users và thay đổi role/status/credits, runs, usage theo nhóm và settings. Chi phí lấy từ backend, giữ null/completeness và provenance, không tự tính giá.

Mapping: `/api/me`; `/api/runs/engines`, `/api/runs`, `/api/runs/{id}`, `/clarifications`, `/result`, `/evidence`, `/usage`; `/api/admin/overview`, `/users`, `/users/{id}`, `/runs`, `/runs/{id}`, `/usage`, `/costs`, `/settings`, `/prices`. Router UI chưa được mount trong composition; đó là thay đổi T0 sở hữu.

## Bằng chứng

- `node --check` JavaScript, `ruff check app/product/ui tests/product/t3` và `git diff --check` đạt.
- Pytest: 14 đạt, 3 bỏ qua do cần database test riêng. TestClient bị kẹt trong sandbox không cho socket; chạy lại ngoài sandbox thành công.
- PostgreSQL disposable `nl2data-t3-ui-disposable`, backup `/tmp/nl2data-t3-before-migration.dump` trước migration và `/tmp/nl2data-t3-after-migration.dump` trước dữ liệu. Chỉ dùng fixture engine và identity synthetic qua harness tạm `/tmp/nl2data-t3-review-server.py` trên loopback.
- Chrome headless: một submission trừ 1 credit, clarification không trừ thêm, trace và cost được tải. Admin: cộng credit, lưu settings, xem run và usage. Đây không phải xác minh toàn bộ yêu cầu end-to-end.
- Ảnh: `/tmp/nl2data-t3-login.png` (sau thay đổi tỷ lệ), `/tmp/nl2data-t3-user.png`, `/tmp/nl2data-t3-admin-verified.png`, `/tmp/nl2data-t3-admin-mobile.png` (ba ảnh sau cùng trước thay đổi tỷ lệ cuối; cần chụp lại). Chưa xác minh mobile user hoặc keyboard đầy đủ.
- Google Easy Auth live, identity boundary, bảo vệ CSRF thực tế và production runtime chưa được xác minh.

## Thiếu và bàn giao T0

1. Chưa hoàn thiện tất cả UX và trạng thái theo wireframe; thiếu các filter run theo user/outcome/thời gian, filter usage theo thời gian/user/engine, pagination result, và review đầy đủ lịch sử, lỗi, từ chối, failure, keyboard, bảng lớn, mobile và loading. Chưa xác minh tất cả các thao tác admin, phân quyền/cross-user qua browser hoặc đối chiếu cost đầy đủ. Giao diện hiện chưa dùng HTMX/Bootstrap như các template hiện có.
2. T0 cần tích hợp `app.product.ui.routes.router` vào product composition, không vào research runtime; kiểm chứng login/logout Easy Auth và identity sau redirect. Server `app.product.dev` yêu cầu `X-Dev-Identity` cho từng request; browser thông thường không tự gửi header này. Harness tạm chỉ dùng local, không đưa vào production.
3. Không thấy middleware xác thực Origin/CSRF trong product composition. Thử nghiệm trực tiếp trên database synthetic: PATCH JSON với Origin ngoài vẫn được API chấp nhận; PATCH `text/plain` trả 422. Kết quả này không chứng minh tấn công browser thành công vì chưa kiểm CORS, cookie và ingress. T0 cần xác định và kiểm chứng cơ chế CSRF/cookie/ingress trước public.
4. Chưa có integration test UI đầy đủ qua disposable PostgreSQL, test injection và escaping toàn diện, hoặc xác minh pricing version thực tế với dữ liệu đã nạp. Các kiểm thử còn thiếu phải chạy trước khi đề nghị hợp nhất.

## Review local

Không dùng server thử nghiệm ngoài loopback. Có thể khởi động container disposable đã dừng và harness tạm bằng `T3_TEST_IDENTITY=user T3_TEST_PORT=18099 PYTHONPATH=. <python-venv> /tmp/nl2data-t3-review-server.py`; dùng `admin` và port khác sau khi dừng server trước vì một database chỉ có một RunManager. Harness chỉ dành kiểm thử synthetic, không thay thế startup production.
