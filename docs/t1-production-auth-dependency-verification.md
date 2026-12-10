# Xác minh authentication và dependency production

Ngày 10/12/2026, quan sát độc lập; không thay đổi Azure hoặc source. T0 sở hữu startup/deployment, T4 sở hữu bảo vệ aggregate Financial. Không bật admission khi các gate chưa đạt.

## Easy Auth và ingress

`nl2data-product`: Easy Auth platform enabled; Google registration có client ID và secret setting `google-client-secret`, scope cấu hình `["openid email profile"]`, `redirectToProvider=google`, `unauthenticatedClientAction=Return401`, không có excluded paths được trả về. Google provider không có trường `enabled` tường minh trong response; không suy đoán trạng thái runtime từ trường null. HTTPS ingress external, `allowInsecure=false`, target port 8080, không có additional port mappings được trả về. Azure metadata cho thấy hai user-assigned identity product và Financial được gắn. App có các Key Vault reference `google-client-id`, `google-client-secret`, `gremlin-key` bằng product MI; không đọc giá trị.

Revision `nl2data-product--0000002` đang Activating, health None, traffic 100%; revision khác ActivationFailed/Unhealthy, traffic 0. Lần thử HTTPS ẩn danh với timeout 8 giây cho `/`, `/api/me`, `/.auth/login/google` ở cả custom domain `nl2data.thuannp6.me` lẫn hostname Azure đều timeout. Không thể kết luận status thực, redirect Google, callback hoặc claim từ các probe này. Không lặp lại startup debugging của T0.

Code UI phục vụ login tại `/` và JavaScript/assets dưới `/product-assets/`; auth sidecar đặt Return401 cho anonymous và không khai báo excluded paths. Đây là xung đột cấu hình có khả năng chặn trang login, cần T0 kiểm chứng sau healthy. Giữ API fail-closed: T0 đánh giá cách công bố trang login và assets theo phạm vi hẹp, hoặc luồng login điều hướng phù hợp, rồi test anonymous `/`, `/product-assets/...`, `/api/me` và `/.auth/login/google`; không áp dụng thay đổi trước khi chứng minh platform xử lý các path dự kiến và mọi API vẫn được bảo vệ. Tài liệu Microsoft chỉ xác nhận built-in endpoint Google và chặn header từ external request qua main ingress; kiểm tra thực bypass/forged headers, ports khác, private network và HTTPS vẫn là gate. [Container Apps authentication](https://learn.microsoft.com/en-us/azure/container-apps/authentication). Auth adapter đòi `auth_typ=google` và claim chính xác `sub`, `email`, `email_verified=true`; Microsoft cho biết claims có thể được ánh xạ và không bảo đảm claim cụ thể. Không tự suy đoán subject hoặc verified email.

## Quy trình owner login và bootstrap sau khi healthy

1. T0 xác minh HTTPS custom domain, certificate và DNS; kiểm tra trong Google OAuth registration có callback chính xác `https://nl2data.thuannp6.me/.auth/login/google/callback` cho canonical domain, và callback Azure FQDN nếu định dùng FQDN đó. Không trích hoặc ghi client secret, authorization code, token, cookie hay header principal. Chỉ dùng domain thực sự đã đăng ký với Google.
2. Kiểm tra anonymous landing page và assets tải được; `/api/me` anonymous trả 401; `/.auth/login/google` khởi đầu chuyển tới Google. Thử request giả mạo identity bằng synthetic subject qua ingress chính: không được trở thành authenticated principal. Xác minh không có đường truy cập container/port bypass sidecar. Nếu không đạt, dừng.
3. Owner đăng nhập Google bằng `nguyenphuocthuan.itqnu@gmail.com` trên browser của owner, không chia sẻ credential/cookie. Sau callback, `/api/me` phải trả ADMIN, ACTIVE, email được xác minh và credits; kiểm tra redirect `/product/admin`. Nếu 401, dừng: chỉ kiểm tra có/không có tên claims `sub`, `email`, `email_verified` trong môi trường tin cậy, không in giá trị claim hay token. Không cấp role bằng email trực tiếp hoặc sửa DB để bỏ qua bootstrap.
4. PostgreSQL admin kiểm tra chỉ đọc: `SELECT count(*) FROM product_settings WHERE bootstrap_user_id IS NOT NULL;` kỳ vọng 1; kiểm tra đúng user ID/role/status qua join với `product_users` và một audit `bootstrap_admin`, không ghi subject hay email vào báo cáo. Kiểm tra lần đăng nhập lại không cấp credits hay ADMIN lần nữa. Đối chiếu schema/action hiện hành trước query vì T0 có thể thay đổi integration.
5. Trước pricing initialization cần owner đã bootstrap, migration head đúng, backup product đã xác minh và phê duyệt thao tác ghi. Trong workload product với MI đúng, T0 chạy `python -m app.product.admin.initial_prices --actor-id <verified-admin-uuid>` theo hợp đồng; kiểm tra hai price record và audit sau đó. Đây là hành động ghi, không chạy trong phiên read-only này.

## Dependency gates

Metadata Azure ghi nhận `Search Index Data Reader` tại đúng index `nl2data-financial-r2` và `Key Vault Secrets User` tại secret `nl2data-gremlin-readonly-key`; không chứng minh data plane hoặc chứng minh giá trị key read-only. Các reference Key Vault trong Container App đã tồn tại, chưa kiểm chứng resolver từ revision healthy. Bằng chứng T2 `0e68992`: graph có retrieval contract tương đương khi đọc qua môi trường đã kiểm tra, raw payload lệch; chưa chạy từ ACA.

Khi revision healthy, dùng chính runtime đã được T0 triển khai và hai MI gắn vào nó, không in tokens hoặc business rows:

- Product MI: kết nối product DB với TLS verify-full, xác nhận `current_user`, database, kết nối thành công và privileges; Financial MI: kết nối `financial` bằng token MI riêng, xác nhận `current_user`, TLS, không role membership, SELECT trên tám bảng được duyệt và không có write/DDL/TEMP; xác nhận Financial MI không CONNECT product DB. Các kiểm thử T1 bằng `SET LOCAL ROLE` chỉ chứng minh PostgreSQL role, không chứng minh token runtime.
- Search: dùng product MI gọi API chỉ đọc giới hạn index `nl2data-financial-r2`, chỉ báo status và số kết quả, không in nội dung; kiểm tra access ở scope khác bị từ chối nếu có endpoint không nhạy cảm phù hợp.
- Gremlin: xác minh reference được resolve ở workload và truy vấn chỉ đọc không in key hoặc payload nhạy cảm. Chạy verifier T2 `python -m app.product.graph_verifier` trong môi trường runtime đã cấu hình; chỉ ghi kết quả tổng hợp và đối chiếu T2, không dùng inference.
- Trước/sau mỗi kiểm tra ghi revision image và timestamp; không suy ra health của dependency từ `/healthz`.

## Kết quả hiện tại

Truy vấn chỉ đọc PostgreSQL product: migration `0060_admission_limit`, bootstrap marker 0, admin settings 0, price records 0. Bằng chứng IAM là control plane; các kiểm tra token runtime/data plane đang chờ revision healthy. Không có secret hoặc token được ghi trong tài liệu này.
