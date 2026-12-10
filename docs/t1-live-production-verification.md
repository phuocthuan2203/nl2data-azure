# Kiểm chứng production live 10/12/2026

Revision `nl2data-product--0000005`, replica `nl2data-product--0000005-9d88d8f6b-pgz6n`, Healthy, 100% traffic. Kiểm tra từ shell replica qua `az containerapp exec`; không thay cấu hình, không in secret, token hay dữ liệu Financial và không gọi inference. Shell đã đóng. T0 xác minh Google login và bootstrap trước phiên này.

## Kết quả runtime

- Product MI thực `azure-experiment-api-mi`: lấy PostgreSQL Entra token từ managed identity, kết nối TLS theo cấu hình runtime thành công; `current_user=azure-experiment-api-mi`, `current_database=nl2data_product`.
- Financial MI thực `nl2data-financial-mi`: lấy token MI riêng, kết nối `financial` thành công, không có membership. Kiểm tra metadata cho thấy không CREATE trên public và không TEMP database.
- **Không đạt bảo vệ Financial:** Financial MI có SELECT trên toàn bộ tám bảng raw `public`; `SELECT 1 FROM public.account WHERE false` thực sự thành công mà không đọc bản ghi. Không có asset `public_financial` trong catalog đã kiểm tra. Bốn aggregate được mô tả tại [bàn giao T4](../../nl2data-product-integration/docs/t4-public-financial.md) chưa có bằng chứng provision trên database live. Phải giữ admission đóng; T4/T0 cần provision/review dưới quyền và backup được phê duyệt, thu hồi quyền raw theo kế hoạch của họ và kiểm thử lại bằng token thực.
- Isolation: Financial MI thử kết nối `nl2data_product` bị lỗi `OperationalError`; catalog trước đó xác nhận thiếu CONNECT, nhưng kết nối không cung cấp SQLSTATE nên không quy kết chỉ bằng lỗi này. Product MI kết nối thành công vào `financial`: database isolation hai chiều **chưa đạt**. Không sửa grant trong phiên này; T0/T4 cần xác định và thu hồi quyền ngoài phạm vi sau đánh giá consumer.
- Search: product MI token gọi index `nl2data-financial-r2` trả HTTP 200 với phép tìm kiếm top 0 và count; không in document. Đây là data-plane evidence cho index cụ thể, không chứng minh từ chối index khác.
- Cosmos Gremlin: client dùng runtime Key Vault reference đọc graph thành công, 143 vertices và 415 edges, không in payload hay key. `python` gọi `app.product.graph_verifier.verify()` thất bại `FileNotFoundError`: image thiếu `/srv/nl2data/data/financial/knowledge/canonical/i1-financial-v1/manifest.json`. Vì thiếu projection nên chưa chứng minh retrieval contract trên revision production; T0/T2 cần cung cấp artifact projection đã xác minh trong image hoặc cơ chế xác minh được review và chạy lại verifier. Không đồng nhất graph readback với verifier pass.

## HTTP và request protection

HTTPS custom domain: `/` và `/product-assets/login-wireframe.js` 200, `/api/me` và `/product/admin` anonymous 401, `/.auth/login/google` 302 tới `accounts.google.com` với `redirect_uri` canonical `https://nl2data.thuannp6.me/.auth/login/google/callback`. GET `/api/me` với principal header synthetic trả 401. POST anonymous `/api/runs` với origin khác hoặc thiếu origin đều trả 401 tại Easy Auth: không chứng minh CSRF/origin guard cho session đã xác thực. Không sử dụng cookie owner hoặc yêu cầu owner thao tác kỹ thuật; T0 cần cơ chế kiểm tra authenticated an toàn để xác minh guard.

## Chuyển T0/T4

Giữ admission đóng, không phát hành aggregate cho đến khi grant raw bị thu hồi và tập public được provision, review và kiểm thử role thật. T0 xử lý isolation, image thiếu artifact graph verifier và kiểm thử origin với session test được phê duyệt. Firewall rule tạm `nl2data-product-temporary-azure-services` vẫn là gate cần xử lý theo owner/T0 trước admission; không thay đổi nó trong phiên này. Không coi user đăng nhập ADMIN hoặc health check là xác nhận bảo vệ Financial.
