# T3 — triển khai và kiểm chứng UI

Trạng thái: triển khai UI trong ownership T3; review local dùng backend và dữ liệu synthetic. Chưa xác minh production composition, live Google Easy Auth hoặc shared request protection; các việc đó thuộc T0.

## Chức năng

Router `app.product.ui.routes.router` cung cấp trang và tài nguyên UI cùng account fragment Jinja đã kiểm tra identity. UI lấy `/api/me`, `/api/runs/engines`, `/api/runs` và các endpoint poll, clarification, result, evidence, usage theo run. User có phân trang history và bảng kết quả phía client, polling, clarification và trace inline. New submission dùng một idempotency key cho cùng payload khi retry và khóa nút trong lúc gửi.

Admin dùng `/api/admin/overview`, `/users`, `/runs`, `/usage`, `/costs`, `/settings` và `/prices`; có filter theo contract, phân trang danh sách, lưu lại trang/filter khi quay lại run, điều chỉnh role/status/credits và settings với confirmation. Giá cấu hình được trình bày read-only. Cost và provenance đến từ backend; partial là subtotal và unknown không biến thành zero. Bootstrap 5 và HTMX dùng cùng CDN với research templates; account fragment dùng HTMX, fallback JS dùng `/api/me` khi HTMX không sẵn.

## Bằng chứng

- Browser synthetic: USER vào đúng workspace, chọn engine fixture, double-click chỉ trừ một credit, processing, clarification không trừ thêm credit, answer, 105 dòng kết quả/5 trang, refused, failed, history trên 20 phiên và mở lại, trace, cost và account; engine tắt, admission đóng, hết credit đều hiển thị trạng thái/lỗi.
- Browser synthetic: ADMIN overview, filter và pagination user/run, quay lại đúng trang run, role đổi và đổi lại, disable account synthetic, set/cộng/trừ credit, settings lưu, usage và run detail. API từ chối hạ quyền admin active cuối với 409; tài khoản thường bị từ chối admin 403 và run của user khác trả 404.
- Cost: hai run đo synthetic có subtotal khác nhau `0.003200000000` và `0.001200000000` USD, run thiếu evidence là unknown. Tổng subtotal từ 27 run khớp overview; aggregate là partial. Giá và dữ liệu đó chỉ thuộc fixture, không đại diện giá/billing production.
- `render-check.mjs` báo 0 lỗi layout, 1 cảnh báo radio input nhỏ hơn 44px tại 375px; label bao quanh là vùng chạm lớn hơn 44px. Script không tự thoát sau khi in báo cáo và bị `timeout` dừng (exit 124), nên không coi script là chạy thành công.
- Sidebar history cuộn độc lập với main; mobile menu mở, Escape đóng và trả focus. Chrome headless có Bootstrap và HTMX; account được tải qua HTMX. Các ảnh cuối: `/tmp/t3-final-login-desktop.png`, `/tmp/t3-final-user-desktop.png`, `/tmp/t3-final-user-mobile.png`, `/tmp/t3-final-admin-desktop.png`, `/tmp/t3-final-admin-mobile.png`.
- Test lifecycle với database disposable, bao gồm idempotency, clarification và owner isolation: chạy cùng regression được 16 passed, 3 skipped, 1 warning deprecation từ TestClient. Ba test PostgreSQL bị skip đã được chạy riêng trên database disposable sao lưu trước migration và dữ liệu: 3 passed. Sau thay đổi nhãn synthetic, regression độc lập: 15 passed, 3 skipped (chính ba test đã chạy riêng). Ruff, `node --check` và `git diff --check` đạt. Cần tiếp tục browser acceptance đầy đủ trên runtime tích hợp thực và accessibility audit chuyên sâu; không coi ảnh hay test synthetic là kiểm chứng production.

## Review local

Runtime chỉ bind `127.0.0.1:8098`. Container `nl2data-t3-ui-disposable` sử dụng database `product_dev_disposable`, đã backup trước migration và trước thay đổi synthetic tại `/tmp/nl2data-t3-before-migration.dump`, `/tmp/nl2data-t3-20261209-review-backup.dump` và `/tmp/nl2data-t3-before-integration-tests.dump`.

Nếu server chưa chạy, khởi động lại từ T3:

```bash
docker start nl2data-t3-ui-disposable
NL2DATA_PRODUCT_DEV_DATABASE_URL='postgresql+psycopg://postgres@127.0.0.1:55496/product_dev_disposable' T3_REVIEW_IDENTITY=user T3_REVIEW_METERED=1 PYTHONPATH=. /home/thuannp6/development/nl2data-azure/.venv/bin/python tests/product/t3/local_review.py
```

Dùng `http://127.0.0.1:8098/__review/identity/user`, `/__review/identity/admin` hoặc `/__review/identity/none` để chọn identity fixture. Các URL này và banner synthetic chỉ tồn tại trong harness loopback, không thuộc production. Không dùng harness hoặc database này cho dữ liệu thật.

## T0 cần thực hiện

1. Mount `app.product.ui.routes.router` trong product composition, không mount vào research runtime; route `/product/fragments/account` cần các dependency identity/user service đang có.
2. Nối và kiểm chứng Google Easy Auth, redirect và logout, identity boundary, cookie, CSP/CDN và shared CSRF/request protection. Test local chỉ xác nhận behavior synthetic; các ranh giới này không do T3 thay đổi.
3. Chạy browser acceptance và regression trên composition đã tích hợp; kiểm tra các điều kiện viewport/assistive technology và pricing provenance với dữ liệu thực được phép. Không triển khai hay merge chỉ dựa trên fixture này.
