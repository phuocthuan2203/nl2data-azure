# T0 — Hợp đồng backend product và bàn giao

Trạng thái: nền tảng cục bộ; chưa phải runtime production. Research runtime và freeze không thay đổi. Các worker bắt đầu từ commit T0 trên nhánh riêng; không sửa file ngoài ownership. Coordinator tích hợp, xử lý xung đột hợp đồng và nối runtime sau khi kiểm thử. Không mở evaluator, gọi inference trả phí, thay Azure hoặc push.

## Hợp đồng chung

- `app.product.contracts`: `VerifiedIdentity` chỉ nhận Google và subject không rỗng; adapter có trách nhiệm xác minh nguồn claim, `email_verified` và subject trước khi tạo object. `Principal` chứa UUID user, role và status đã lưu; `owner_id` là chuỗi UUID. `require_active` và `require_admin` là guard đồng bộ; không dựa vào email để cấp quyền sau bootstrap.
- `product_users` giữ `(provider, subject)` duy nhất, role, status và balance; tạo user mới cùng 30 credits trong một transaction, không cấp lại khi đăng nhập. Disable/remove là trạng thái mềm; giữ identity, lịch sử và audit. Chưa có chính sách tái kích hoạt hoặc ẩn dữ liệu cá nhân: không tự xóa dữ liệu.
- `product_settings` có tối đa một hàng `id=1`, `admission_enabled` và `bootstrap_user_id`. Hàng chưa tồn tại nghĩa là admission đóng. T1 tạo hàng atomically nếu thiếu, khóa hàng và chỉ bootstrap một lần nếu marker null và identity Google có email khớp đã xác minh; ghi ADMIN, marker và audit trong cùng transaction. Không bootstrap lại khi role hoặc trạng thái thay đổi. Không dùng email để liên kết subject khác. Bảo vệ marker khỏi sửa bởi admin API.
- `AdmissionService.admit(principal, request, key)` trả `RunView`; key bắt buộc, tối đa 128 ký tự, phân vùng theo user. T2 chuẩn hóa request rồi hash; cùng key/cùng payload trả run cũ, cùng key/khác payload trả 409. Kiểm tra request trước admission; trong một transaction khóa settings/user, kiểm tra active, switch, balance, tạo run/message/transition/admission và trừ một credit. Không gọi `RunManager.start` rồi trừ riêng. Commit trước enqueue; cơ chế recovery phải đảm bảo run đã commit được xử lý sau crash và không tạo run thứ hai. Clarify/correction/retry không qua admission; failed/refused đã admit không hoàn credit. Thiết kế khóa phải ngăn race giữa switch, disable và admission. Chạy năm run độc lập đồng thời, không truyền context giữa run.
- `runs.owner_id` của product là UUID user dạng chuỗi. Mọi poll, resume, abandon, result, evidence, history lọc owner server-side; trả 404 cho run không thuộc user. Admin monitoring là API riêng có guard, không mở evidence người dùng mặc định. Run nghiên cứu cũ không được tự gán owner product.
- `product_audit_events` ghi actor, subject, action, thời điểm và metadata tối thiểu; role/status/quota/config mutation và bootstrap cùng transaction với audit. Không xóa user hoặc cascade history. Không ghi credential hoặc claim nhạy cảm vào audit.
- Observability dùng `app.application.measurement` và evidence có sẵn; tách chat/embedding, token, latency, cost và completeness. Thiếu dữ liệu trả `null`/incomplete, không chuyển thành zero. Giá phải có version; không tự tạo giá.
- Migration `0003_product_foundation` nối `0002_result_reference`, không chạy ở đây. Backup database trước mọi migration. T0 sở hữu các file schema, contracts và migration đã commit; worker không sửa chúng. Migration worker mới dùng revision riêng: T1 `0010`, T2 `0020`, T4 `0030`; mỗi migration bắt đầu từ `0003` và coordinator tạo merge revision sau tích hợp, không sửa revision đã giao. Nếu cần thay schema chung, báo coordinator trước.

## Ranh giới production

`app.main` hiện dùng local owner cố định và **không an toàn để public**. Product composition phải fail closed nếu thiếu cấu hình Easy Auth, principal resolver, quota admission hoặc giới hạn tin cậy mạng. Chỉ nhận identity từ Easy Auth khi đã chứng minh client không thể giả mạo hoặc bypass proxy, và chỉ dùng claim Google subject/email đã xác minh; thiếu claim cần thiết thì từ chối bootstrap. Injection test chỉ qua dependency override trong ứng dụng test, không qua header client hoặc switch có thể bật trên production. Không có password auth. Easy Auth, Key Vault và Google live chờ deployment; không đọc secret ở T0. CSRF/cookie, cấu hình ingress và xử lý verified claims phải được kiểm chứng trước public release.

## Ownership và đường khởi chạy

Mỗi worker bắt đầu bằng `cd /tmp/nl2data-product-t1` (hoặc `-t2`, `-t4`) rồi khởi chạy Codex tại đó với assignment tương ứng dưới đây. Không chạy đồng thời trên cùng worktree. Các đường dẫn dưới đây là độc quyền, gồm test và migration có prefix tương ứng; file khác chỉ đọc. Không sửa manifest chung; báo dependency cho coordinator. Commit Conventional Commit trên branch của mình, không push. Tất cả test dùng synthetic, không truy cập evaluator hoặc Azure.

| Worker | File độc quyền | Nhiệm vụ và kiểm thử |
|---|---|---|
| T1 | `app/product/identity/`, `app/product/users/`, `tests/product/t1/`, `migrations/versions/0010_*.py` | Easy Auth adapter, local test override, user lifecycle và FastAPI dependencies, bootstrap một lần theo hợp đồng. Kiểm thử forged header/bypass, thiếu/sai verified claims, subject binding, race bootstrap, user mới chỉ cấp 30, persisted role, disabled/removed và test injection không thể dùng production. |
| T2 | `app/product/admission/`, `app/product/history/`, `tests/product/t2/`, `migrations/versions/0020_*.py` | Atomic admission, idempotency, ownership và history; tích hợp `RunManager` qua interface và thay đổi shared manager do coordinator thực hiện theo patch đề xuất, không sửa trực tiếp. Kiểm thử PostgreSQL concurrency, duplicate khác/cùng payload, hết quota, switch/disable race, rollback, restart/enqueue recovery, owner isolation, clarification miễn phí, năm run và invalid request. |
| T4 | `app/product/admin/`, `tests/product/t4/`, `migrations/versions/0030_*.py` | Admin service/router cho user CRUD mềm, role, credit grant, config, switch, monitoring và aggregate usage. Kiểm thử admin guard, audit atomically, history khi remove, concurrent grant/admission, unknown usage/cost, latency và các filter. Không sửa schema chung hay tích hợp router vào `app.main`. |

T1, T2 và T4 có thể triển khai độc lập trên fixture của contracts; tích hợp thực phụ thuộc T1 resolver, T2 admission và coordinator nối runtime. Không áp dụng migrations trên database chung khi chưa backup. T4 không sở hữu admin bootstrap marker. T2 và T4 phối hợp semantics transaction qua contract, không chia sẻ file.

## Giao diện cho T3

Đây là contract cần triển khai, không phải endpoint hiện đã tồn tại. Product API cần `GET /api/me` trả user ID, role, status và credits; `POST /api/runs` nhận `StartRequest` và `Idempotency-Key`, trả `RunView`; `GET /api/runs` trả history của principal; poll/result/evidence/resume dùng run ID và ownership như API hiện có. Lỗi: 401 thiếu identity, 403 account bị khóa hoặc thiếu role, 404 không có quyền trên run, 409 key trùng payload khác, 422 request không hợp lệ, 503 admission đóng hoặc queue không sẵn sàng; T2 định nghĩa mã hết quota nhất quán khi triển khai. Admin API riêng chỉ ADMIN, trả null và completeness cho số đo thiếu. UI cần giữ key qua retry cùng submission và tạo key mới cho câu hỏi mới. Đây là interface chuẩn bị cho wireframe; không triển khai UI trước owner duyệt.

## Kiểm chứng còn thiếu

Migration và transaction cần kiểm thử PostgreSQL riêng sau backup; live Easy Auth/Key Vault, ingress, recovery, độ đồng thời, chi phí và dataset licensing/privacy là release gates. Các quyết định cần owner: chính sách khôi phục account removed và quy tắc lưu/xóa dữ liệu cá nhân; tiếp tục các phần độc lập trong khi chờ.
