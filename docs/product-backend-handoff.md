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

Mỗi worker bắt đầu bằng `cd /tmp/nl2data-product-t1` (hoặc `-t2`, `-t3`, `-t4`) rồi khởi chạy Codex tại đó với assignment tương ứng dưới đây. Không chạy đồng thời trên cùng worktree. Các đường dẫn dưới đây là độc quyền, gồm test và migration có prefix tương ứng; file khác chỉ đọc. Không sửa manifest chung; báo dependency cho coordinator. Commit Conventional Commit trên branch của mình, không push. Tất cả test dùng synthetic, không truy cập evaluator hoặc Azure.

| Worker | File độc quyền | Nhiệm vụ và kiểm thử |
|---|---|---|
| T1 | `app/product/identity/`, `app/product/users/`, `tests/product/t1/`, `migrations/versions/0010_*.py` | Easy Auth adapter, local test override, user lifecycle và FastAPI dependencies, bootstrap một lần theo hợp đồng. Kiểm thử forged header/bypass, thiếu/sai verified claims, subject binding, race bootstrap, user mới chỉ cấp 30, persisted role, disabled/removed và test injection không thể dùng production. |
| T2 | `app/product/admission/`, `app/product/history/`, `tests/product/t2/`, `migrations/versions/0020_*.py` | Atomic admission, idempotency, ownership và history; tích hợp `RunManager` qua interface và thay đổi shared manager do coordinator thực hiện theo patch đề xuất, không sửa trực tiếp. Kiểm thử PostgreSQL concurrency, duplicate khác/cùng payload, hết quota, switch/disable race, rollback, restart/enqueue recovery, owner isolation, clarification miễn phí, năm run và invalid request. |
| T3 | `app/product/ui/`, `app/web/templates/product/`, `app/web/static/product/`, `tests/product/t3/` | Thiết kế User Side và Admin Side cùng owner; chỉ triển khai production UI sau khi owner phê duyệt wireframe rõ ràng. Dùng FastAPI, Jinja2, HTMX và Bootstrap 5. Kiểm thử luồng UI, accessibility, trạng thái lỗi và owner isolation qua fixture synthetic. |
| T4 | `app/product/admin/`, `tests/product/t4/`, `migrations/versions/0030_*.py` | Admin service/router cho user CRUD mềm, role, credit grant, config, switch, monitoring và aggregate usage. Kiểm thử admin guard, audit atomically, history khi remove, concurrent grant/admission, unknown usage/cost, latency và các filter. Không sửa schema chung hay tích hợp router vào `app.main`. |

T1, T2 và T4 có thể triển khai độc lập trên fixture của contracts; tích hợp thực phụ thuộc T1 resolver, T2 admission và coordinator nối runtime. Không áp dụng migrations trên database chung khi chưa backup. T4 không sở hữu admin bootstrap marker. T2 và T4 phối hợp semantics transaction qua contract, không chia sẻ file.

## Ranh giới tích hợp T3

T3 tiếp tục thảo luận thiết kế hiện có với owner; worktree mới không chuyển hoặc thay đổi phiên đó. Worktree T3 là `/tmp/nl2data-product-t3`, nhánh `product/t3` bắt đầu tại `c76f356`; đọc bản bàn giao cập nhật từ worktree tích hợp tại `/tmp/nl2data-product-integration/docs/product-backend-handoff.md`. Sau khi owner phê duyệt wireframe, T3 sở hữu các đường dẫn UI trong bảng trên; không sửa `app/main.py`, router nghiên cứu, backend T1/T2/T4, schema, migration hoặc contract chung. Coordinator nối router và xử lý thay đổi file chung. T3 dùng fixture theo contract bên dưới trong khi backend chưa tích hợp; acceptance tích hợp phụ thuộc T1 authentication, T2 admission/history, T4 admin API và coordinator composition. Không coi fixture là xác minh production.

## Giao diện cho T3

Đây là contract cần triển khai, không phải endpoint hiện đã tồn tại. Product API cần `GET /api/me` trả user ID, role, status và credits; `POST /api/runs` nhận `StartRequest` và `Idempotency-Key`, trả `RunView`; `GET /api/runs` trả history của principal; poll/result/evidence/resume dùng run ID và ownership như API hiện có. Lỗi: 401 thiếu identity, 403 account bị khóa hoặc thiếu role, 404 không có quyền trên run, 409 key trùng payload khác, 422 request không hợp lệ, 503 admission đóng hoặc queue không sẵn sàng; T2 định nghĩa mã hết quota nhất quán khi triển khai. Admin API riêng chỉ ADMIN, trả null và completeness cho số đo thiếu. UI cần giữ key qua retry cùng submission và tạo key mới cho câu hỏi mới. Đây là interface chuẩn bị cho wireframe; không triển khai UI trước owner duyệt.

## Kiểm chứng còn thiếu

Migration và transaction cần kiểm thử PostgreSQL riêng sau backup; live Easy Auth/Key Vault, ingress, recovery, độ đồng thời, chi phí và dataset licensing/privacy là release gates. Các quyết định cần owner: chính sách khôi phục account removed và quy tắc lưu/xóa dữ liệu cá nhân; tiếp tục các phần độc lập trong khi chờ.

## T0 tích hợp T1/T2 — hợp đồng hiện hành

Product composition bật bằng `NL2DATA_RUNTIME_MODE=product` và yêu cầu operator xác nhận `NL2DATA_PRODUCT_IDENTITY_BOUNDARY=easy-auth-private-ingress`; thiếu giá trị này startup thất bại. Đây là khai báo triển khai, không tự chứng minh ingress an toàn. Easy Auth phải loại bỏ header client và ngăn bypass ingress; mapping claim Google thực và ingress là cổng deployment. Chế độ mặc định `research` giữ runtime cũ và không được public. Product chỉ mount router product, không mount API/web research. Test identity dùng dependency override nội bộ, không bật tin cậy header.

Các endpoint hiện có yêu cầu principal active: `GET /api/me` trả `id`, `email`, `display_name`, `role`, `status`, `credits`, `destination`; `GET /api/runs/engines` trả danh sách `engines` và `profiles`; `POST /api/runs` nhận `engine`, `target`, `question`, `profile` và header `Idempotency-Key`, trả 202 cùng `RunView` và `X-Credits-Remaining`. Key cùng payload trả run cũ, payload khác trả 409. `GET /api/runs?limit=&offset=` trả `items` và `next_offset`; `GET /api/runs/{id}`, `/result`, `/evidence`, `POST /api/runs/{id}/clarifications` với `{ "reply": "..." }` và `/abandon` dùng ownership server-side. Trạng thái `QUEUED`, `PROCESSING`, `WAITING`, `COMPLETED`, `FAILED`; `terminal_action` phân biệt `ANSWER`/`REFUSE`, `outcome_reason` và `error` mô tả failure; answer có result riêng. Chỉ `financial` là target hợp lệ. 401 là identity thiếu/không hợp lệ, 403 account bị vô hiệu hoặc thiếu role, 404 run/result không thuộc owner hoặc không tồn tại, 409 xung đột key/trạng thái, 422 payload/key không hợp lệ, 402 hết credit, 503 switch đóng, queue đầy hoặc dịch vụ chưa sẵn sàng. Endpoint admin và điều hướng UI chưa triển khai; `destination` là gợi ý, không thay thế authorization. History dùng offset, có thể thay đổi giữa các trang khi có run mới.

### Bàn giao T4

- Dùng `app.product.users.api.current_principal` và `admin_principal`; kiểm tra role/status đã lưu trong transaction mutation khi cần chống race với việc disable/demote. `UserService` resolve subject, `User.credits` là balance; không gọi lại bootstrap để cấp role. T4 không sửa bootstrap marker.
- Mọi transaction cùng chạm settings và user khóa `Settings(id=1)` trước `User(id)`; admission cũng theo thứ tự này. Đồng bộ disable, role và grant với user row lock; audit ghi cùng transaction. Không xóa user hoặc run. Hàng settings thiếu nghĩa là admission đóng; tạo singleton bằng insert on conflict an toàn khi cần, không reset marker.
- `RunManager.admit_persisted` quản lý lock, capacity, cancellation và enqueue sau commit; T4 không gọi admission hoặc queue nội bộ. Run, span, usage đã có trong `app.persistence.schema`; dùng `summarize_usage` và `summarize_durations`, giữ null/completeness khi thiếu bằng chứng. `app.product.observability.RunCostEstimator.estimate(run_id, spans, usage)` trả `RunCostEstimate(run_id, estimated_cost, currency, pricing_version, complete)`; T4 hiện thực adapter trong `app/product/admin/`, không thay thế hoặc ghi đè usage gốc. Cost không rõ là null, completeness false; bản complete phải có currency và version giá. Chưa có cost estimator tích hợp.

## Hợp đồng tích hợp T4 cho T3

Phần này thay thế các mô tả dự kiến T3/T4 phía trên. Product API dùng principal đã xác thực; USER chỉ truy cập run của mình, ADMIN truy cập `/api/admin/*`. `/api/me` trả `id`, `email`, `display_name`, `role`, `status`, `credits`, `destination`; UI dùng role để điều hướng, backend luôn kiểm tra lại quyền. Login thực dùng Easy Auth; identity test bên dưới chỉ dành cho local.

| Màn hình | Route và payload thực tế |
|---|---|
| Câu hỏi mới | `GET /api/runs/engines` trả `engines`, `profiles` đang hỗ trợ và được bật; target hiện là `financial`. `POST /api/runs` nhận `{engine,target,profile,question}` và `Idempotency-Key` (1–128 ký tự); trả 202 `RunView` và header `X-Credits-Remaining`. Giữ key qua retry cùng payload, tạo key mới cho câu hỏi mới. |
| Lịch sử | `GET /api/runs?limit=20&offset=0` trả `{items,next_offset}`; limit 1–100. Mỗi item có `run_id`, `question`, `engine`, `created_at`, `status`, `outcome_reason`. Offset không ổn định nếu có run mới. |
| Xử lý và clarification | `GET /api/runs/{id}` trả `run_id`, `owner_id`, `status`, `initial_action`, `terminal_action`, `outcome_reason`, `response`, `error`. `POST /api/runs/{id}/clarifications` nhận `{reply}`; `/abandon` là POST. Clarification không trừ credit. |
| Answer, refusal, failure | `COMPLETED` với `terminal_action` ANSWER hoặc REFUSE; `FAILED` có `outcome_reason`, `error`; `WAITING` cần clarification. `GET /api/runs/{id}/result` lấy kết quả answer; `GET /api/runs/{id}/evidence` lấy evidence đã lọc. 404 khi không có result hoặc không thuộc owner. |
| Usage của user | `GET /api/runs/{id}/usage` trả `{run_id,usage,durations,cost}`; chỉ owner active. |
| Users admin | `GET /api/admin/users?limit=&offset=&status=&role=&search=` trả `{total,items}`; limit 1–200. `GET` và `PATCH /api/admin/users/{id}`; PATCH nhận `role`, `status`, `credits` hoặc `credit_delta` (không đồng thời credits và delta). Không cho hạ quyền hoặc disable ADMIN active cuối cùng. Status `REMOVED` là soft remove giữ history và audit; reactivation chưa có policy. |
| Cấu hình | `GET/PATCH /api/admin/settings`; PATCH nhận `admission_enabled`, `initial_credits`, `enabled_engines`. GET thêm `supported_engines`, `effective_runtime_verified`. Default quota áp dụng một lần khi tạo user; danh sách rỗng tắt mọi engine. |
| Giá | `GET/POST /api/admin/prices`; POST nhận `provider`, `model`, `deployment`, `category`, `currency`, `billing_unit_tokens`, `input_rate`, `output_rate`, `cached_input_rate`, `source`, `version`, `effective_at`, `region`, `deployment_type`. Giá là cấu hình append-only, không có rate production mặc định. |
| Giám sát | `GET /api/admin/runs?limit=&offset=&user_id=&engine=&status=&outcome=&start=&end=` trả `{total,items}`; `GET /api/admin/runs/{id}` trả run, usage, durations, cost và evidence tóm tắt. `GET /api/admin/overview`, `/api/admin/usage`, `/api/admin/costs?group_by=day\|user\|engine\|category` hỗ trợ filter `start`, `end`, `user_id`, `engine`. |

Thời gian là ISO-8601 có timezone; filter `start` inclusive, `end` exclusive. Duration là giây, token là số đếm, cost là decimal string USD ước tính, không phải hóa đơn. `cost` có `completeness` (`complete`, `partial`, `unknown`), `known_subtotal_usd`, `chat_usd`, `embedding_usd`, `unknown_attempts`, `provenance`; partial là subtotal đã biết, không phải tổng đầy đủ. Null biểu thị chưa biết; hiển thị loading khi request đang chạy và unavailable khi null hoặc thiếu evidence, không đổi thành 0. Price provenance chứa version, hiệu lực, nguồn và vùng. Model do provider trả về được lưu trong product mode; attempt không có response có model `unknown`, không tự định giá.

Mã lỗi: 401 thiếu identity, 403 thiếu quyền hoặc account disabled, 404 không có tài nguyên/không thuộc owner, 409 xung đột trạng thái hoặc key, 422 dữ liệu không hợp lệ, 402 hết credit, 503 admission đóng, engine tắt, queue đầy hoặc service chưa sẵn sàng. Settings và user được khóa theo thứ tự settings rồi user; audit commit cùng mutation. Giá thực tế cần owner xác minh trước khi nhập.

### Chạy local cho T3

Chỉ dùng trên máy local tin cậy; server dev có identity giả lập, không đưa lên production hoặc public. Ví dụ sau tạo database disposable riêng và sao lưu trước migration; đổi port nếu 55495 đã được dùng. Chạy từ worktree tích hợp với Python và dependencies trong virtualenv của project:

```bash
docker run -d --name nl2data-product-dev -e POSTGRES_HOST_AUTH_METHOD=trust \
  -e POSTGRES_DB=product_dev_disposable -p 127.0.0.1:55495:5432 postgres:16
docker exec nl2data-product-dev pg_isready -U postgres -d product_dev_disposable
docker exec nl2data-product-dev pg_dump -U postgres -d product_dev_disposable -Fc > /tmp/product-dev-before-migration.dump
export NL2DATA_PRODUCT_DEV_DATABASE_URL='postgresql+psycopg://postgres@127.0.0.1:55495/product_dev_disposable'
PYTHONPATH=. python - <<'PY'
import os
from alembic import command
from alembic.config import Config
config = Config()
config.set_main_option("script_location", "migrations")
config.set_main_option("sqlalchemy.url", os.environ["NL2DATA_PRODUCT_DEV_DATABASE_URL"].replace("%", "%%"))
command.upgrade(config, "head")
PY
PYTHONPATH=. python -m app.product.dev
```

Server bind `127.0.0.1:8098`, engine `fixture`, profile `fixture`; không gọi Azure hoặc inference trả phí. Gửi header `X-Dev-Identity: admin`, `user` hoặc `other`; gọi `/api/me` với `admin` trước để bootstrap local, rồi `PATCH /api/admin/settings` với `{ "admission_enabled": true, "enabled_engines": ["fixture"] }`. Câu hỏi `clarify`, `refuse`, `fail` và các câu khác kích hoạt fixture tương ứng. Dữ liệu và identity local là synthetic; không dùng database nghiên cứu hoặc credential thật.

### Giá khởi tạo đã được owner xác minh

Sau migration `0040_price_provenance` và sau khi bootstrap ADMIN, chạy `python -m app.product.admin.initial_prices --actor-id <admin-uuid>` với `NL2DATA_APP_DATABASE_URL` trỏ tới database product. Lệnh ghi hai price records và audit trong một transaction, chạy lại an toàn nếu dữ liệu trùng chính xác, từ chối xung đột lịch sử; không dùng Key Vault. Sao lưu database trước migration và trước thao tác dữ liệu. Không tự chạy lệnh này trên database production trong phiên tích hợp.

Pricing set `azure-global-standard-20261209-v1` chứa hai version riêng cho chat và embedding. Provenance trả `pricing_set`, `model_version`, `verification_status`, `verified_on`, `reference_region`, `meter_ids`, `verification_note`, `source`, `effective_at`, `region`, `deployment_type`; embedding là `cross_region_reference`, chat là `region_verified`. `cost.currency` là `USD`; `known_subtotal_usd`, `chat_usd`, `embedding_usd` là decimal strings. `usage.complete` và `cost.completeness` đánh giá coverage dữ liệu và phép tính; không suy ra trạng thái xác minh giá. Cost là ước tính AI, không phải Azure billing hay tổng chi phí hạ tầng.

## Product web composition và bảo vệ request

Product runtime yêu cầu `NL2DATA_PRODUCT_ORIGIN` là origin HTTPS chính xác, ví dụ `https://nl2data.thuannp6.me`, bên cạnh `NL2DATA_RUNTIME_MODE=product` và `NL2DATA_PRODUCT_IDENTITY_BOUNDARY=easy-auth-private-ingress`. Thiếu origin hoặc cấu hình HTTP khiến startup thất bại. Origin là cấu hình tin cậy, không lấy từ `Host`, `Forwarded` hay `X-Forwarded-*`; scheme, hostname và port phải khớp. Chỉ một origin được hỗ trợ. Nếu production truy cập qua hostname khác, request thay đổi trạng thái sẽ bị từ chối đến khi deployment thống nhất origin canonical.

Tất cả `POST`, `PUT`, `PATCH`, `DELETE` và phương thức không an toàn khác trong product đều phải có một `Origin` cùng origin. Nếu không có `Origin`, backend kiểm tra origin của `Referer`; nếu thiếu cả hai, có giá trị `null`, không hợp lệ, trùng header hoặc khác origin, trả **403** `{ "detail": "Request origin rejected" }` trước khi mutation. `Origin` sai không được cứu bằng `Referer`. Browser tự cung cấp các header này cho request phù hợp; T3 không tự đặt `Origin`, không cần CSRF token hoặc custom header. Same-origin JSON `fetch`, HTMX và form thông thường dùng cùng quy tắc; tránh `Referrer-Policy: no-referrer` nếu tương tác có thể không gửi `Origin`. Client không phải browser cũng phải cung cấp bằng chứng hợp lệ, nhưng origin không xác thực client. UI hiển thị lỗi 403 và không tự retry mutation như một request mới. Giữ idempotency key cũ khi retry submission đã được chấp nhận hoặc có kết quả không chắc chắn.

Kiểm tra origin không thay thế identity, role hay ownership; không mount CORS cho origin ngoài hoặc cho phép ingress thêm CORS rộng. [Azure Container Apps Easy Auth](https://learn.microsoft.com/en-us/azure/container-apps/authentication) dùng cookie trong browser và chỉ bảo vệ main HTTP ingress; [FastAPI CORS](https://fastapi.tiangolo.com/tutorial/cors/) không phải cơ chế CSRF. Xác minh deployment thực: HTTPS, cấu hình cookie/SameSite phù hợp, Easy Auth bảo vệ ingress, header identity do platform inject và không có đường bypass. Test local không chứng minh các điều kiện này.

Khi T3 hoàn tất và branch được tích hợp, mount router theo interface đã hỗ trợ:

```python
from app.main import create_app
from app.product.ui.routes import router

app = create_app(product_ui_router=router)
```

Hoặc gọi `configure_product(..., browser_origin=..., ui_router=router)` khi composition được xây sẵn. Product API và middleware vẫn được mount cùng router; không mount router nghiên cứu trong product. Để thử bằng fixture, `create_dev_app(database_url, ui_router=router)` dùng origin `http://127.0.0.1:8098`, identity `X-Dev-Identity` chỉ có trong factory dev riêng; không có switch environment nào bật identity này trong `create_app` production. T3 cần đưa UI vào branch tích hợp trước khi dùng import trên; T0 không merge hoặc sửa các file UI chưa hoàn tất.

## Tích hợp product và deployment — trạng thái 10/12/2026

UI T3 được owner chấp nhận đã merge vào nhánh product; `create_app` mount router product mặc định. Admin Runs trả question và user, user có display name, credit activity dựa trên admission/audit, reason được ghi cùng audit, usage tách chat/embedding và owner usage trả cost theo attempt. Initial grant cũ không được suy đoán khi thiếu dữ liệu. `/healthz` phản ánh RunManager sẵn sàng, không phải kiểm tra live Search, graph hay Financial.

Product yêu cầu hybrid Search và Cosmos graph; schema-only, graph fixture và identity synthetic không có đường bật trong product runtime. Login Google mới chỉ tạo user khi email đã verify và có trong `NL2DATA_ALLOWED_GOOGLE_EMAILS`, hoặc là email bootstrap cố định; user đã liên kết trước đó vẫn được xác định bằng subject và role đã lưu. Để owner cho phép một USER sau deployment, thêm email Google đã verify vào allowlist của revision product, sau đó người đó đăng nhập và được cấp role USER; không đổi email bootstrap và không tự cấp ADMIN. Cần kiểm chứng cấu hình Easy Auth, claim `sub`, `email`, `email_verified` và tách admin/user trên Azure trước acceptance.

Product dùng managed identity cho Azure AI, Search và PostgreSQL. `NL2DATA_APP_DATABASE_URL` và `NL2DATA_FINANCIAL_CONNINFO` phải không chứa password và đặt `sslmode=verify-full`; app DB và Financial phải là database riêng, role Financial chỉ đọc, không có quyền ghi hoặc role membership làm vô hiệu hóa safety check. `app.product.migrate --backup-file <đường-dẫn-backup>` yêu cầu backup không rỗng và dùng Entra credential để chạy migration; quyền migration thuộc operator được cấp, không dùng database nghiên cứu. Sau bootstrap, `app.product.admin.initial_settings --actor-id <UUID>` và `app.product.admin.initial_prices --actor-id <UUID>` khởi tạo một lần, có audit; chạy lại không ghi đè cấu hình hiện hữu.

### Inventory và điều kiện còn thiếu

| Tài nguyên | Trạng thái metadata đã kiểm tra |
|---|---|
| `azure-experiment-env` | Korea Central, Consumption, Succeeded. |
| `azureexperimente72` | ACR Basic, admin user disabled; managed identity đã có AcrPull. |
| `azure-experiment-pg-ea` | East Asia, PostgreSQL 16 B1ms, Entra enabled và password auth disabled; chỉ thấy database hệ thống, chưa có product hoặc Financial. |
| `azure-experiment-ai` | Hai deployment được duyệt tồn tại, model/version và GlobalStandard khớp cấu hình giá. |
| `azure-experiment-search` | Free, hai index project `nl2data-financial-v1` và `nl2data-financial-r2`; chưa xác minh readback bằng identity product. |
| `azure-experiment-gremlin` | Database `nl2data`, graph `nl2data-financial` tồn tại; chưa xác minh readback hoặc secret reference runtime. |
| `azure-experiment-api-mi` | Có AcrPull, OpenAI User và quyền đọc hai Google secret riêng; đã được cấp Search Index Data Reader giới hạn ở index `nl2data-financial-r2`; chưa kiểm thử data plane bằng managed identity. |

Chưa tạo Container App, database, image ACR hoặc DNS. Trước deployment cần: xác minh credit còn lại và license/privacy Financial; backup và cấp quyền operator Entra để tạo product DB, Financial DB và role read-only; đưa Financial snapshot vào database nghiệp vụ rồi kiểm chứng manifest; thiết lập quyền Search reader được phê duyệt và Key Vault reference hợp lệ cho Gremlin; kiểm chứng Easy Auth và custom domain. [BIRD Mini-Dev](https://huggingface.co/datasets/birdsql/bird_mini_dev/blob/main/README.md) công bố CC BY-SA 4.0 cho dataset card, nhưng điều đó chưa xác minh đầy đủ quyền sử dụng codebook và privacy của Financial. Không mở đăng ký công khai.

`Dockerfile` và `deploy/containerapp.template.yaml` là cấu hình chuẩn bị; template giữ ingress internal, một replica và cố ý fail-closed cho đến khi Easy Auth được xác minh. Chưa được áp dụng hoặc kiểm chứng bởi Azure. Google Easy Auth cần cấu hình riêng; tài liệu [authConfigs](https://learn.microsoft.com/en-us/azure/templates/microsoft.app/containerapps/authconfigs) yêu cầu `clientId` và `clientSecretSettingName`, không ghi giá trị vào Git hoặc báo cáo. DNS record chỉ lấy từ Azure sau khi tạo app và thêm custom domain; không tự suy đoán.

Rollback dự kiến: giữ app nội bộ hoặc ngừng revision mới; chỉ xóa app/revision và product DB được tạo riêng sau khi backup và owner xác nhận không còn dữ liệu cần giữ. Không xóa environment, ACR, PostgreSQL server, Search, Cosmos, AI hoặc resource nghiên cứu dùng chung. Ghi inventory thực tế và dọn các resource deployment riêng trước 10/01/2027.

Ước lượng tham khảo: một replica 0,5 vCPU/1 GiB chạy active liên tục 30 ngày tại Korea Central có compute khoảng 38,88 USD trước free grant, hoặc 33,48 USD nếu toàn bộ free grant còn trống; chưa gồm request, PostgreSQL, storage, ACR, Cosmos, Search, network, logging, thuế và AI. Đây không phải dự toán tổng hay xác nhận còn đủ credit. Rate tham khảo từ [Azure Retail Prices API](https://prices.azure.com/api/retail/prices), cách tính free grant từ [Container Apps billing](https://learn.microsoft.com/azure/container-apps/billing).

### Cập nhật triển khai ngày 2026-12-10

- Owner đã duyệt và Azure đã xác minh role `Search Index Data Reader` cho `azure-experiment-api-mi`, chỉ ở index `nl2data-financial-r2`. Role assignment ID: `33ec9a4d-b13e-470c-9c90-58d11d4b36c0`; xóa assignment này khi teardown. Data-plane access chưa được kiểm thử bằng managed identity.
- Image commit `91380cd187417801984bac08fe1525f129149666` đã publish vào `azureexperimente72.azurecr.io/nl2data-product`; ACR xác nhận digest `sha256:57bf0d3200cb2c9ae985658fc9aff4f4ec73ea8524b2dc9e8c43a276e84706df`. Khi triển khai, tham chiếu bằng digest để tránh tag thay đổi; xóa image khi teardown.
- Owner xác nhận credit còn 97 USD, hết hạn 2027-10-16; deadline teardown vẫn trước 2027-01-10. PostgreSQL, dữ liệu Financial và chi phí vận hành tiếp tục do T1, T2 và T4 xác minh.

### Kiểm tra prerequisite deployment 10/12/2026

- Theo bàn giao T1, hai database product và Financial đã tồn tại; product ở revision `0050_user_display_name`. CA bundle `/etc/ssl/certs/ca-certificates.crt` tồn tại trong image đã publish.
- Kiểm tra metadata bằng Entra admin: Financial chưa có bảng business; managed identity kế thừa `nl2data_readonly`, xung đột với Financial executor. Role này không có SELECT trên 12 bảng product và không có dependency trong `pg_shdepend` được quan sát; chưa chứng minh không có consumer khác. Đang chờ owner phê duyệt thu hồi membership cụ thể; không sửa executor.
- Key Vault chưa có secret Gremlin. Chưa xác minh graph readback hoặc Search bằng managed identity. Không nhập Financial cho đến khi có phê duyệt dữ liệu và quyền sử dụng.
- `initial_settings` bật admission; không chạy trước khi Financial, quyền và dependency sẵn sàng. Easy Auth claim mapping và ranh giới ingress vẫn cần xác minh live; chưa triển khai app.

### Triển khai học thuật 10/12/2026

- Owner duyệt import Financial và đăng ký Google công khai, nhưng chưa cho phép tiết lộ bản ghi cá nhân hoặc không có quyền. Snapshot đã import vào database `financial` sau backup `/tmp/nl2data-financial-preimport-20261210.dump`; kiểm tra 8 bảng, 1.079.680 dòng, hash từng bảng và catalog thành công. Backup tạm đã kiểm tra archive, chưa restore thử hoặc lưu bền vững.
- Đã cấp SELECT cho managed identity trên đúng tám bảng; metadata báo không có quyền ghi. Membership `nl2data_readonly` chưa thu hồi vì chưa chứng minh mọi consumer không bị ảnh hưởng; executor tiếp tục từ chối membership.
- Key Vault chứa `nl2data-gremlin-readonly-key` (Cosmos account-wide read-only key); secret-scoped role assignment `92dcb23f-210c-4c6f-8108-37c39ece6da8`. Readback graph có 143 vertex, 415 edge nhưng nội dung một số KnowledgeUnit lệch projection; không sửa graph dùng chung.
- Admission phải đóng tới khi xác nhận quyền dữ liệu, chặn lộ bản ghi, giới hạn chi phí cho đăng ký công khai, runtime identity và graph đúng projection. Chưa cấu hình Easy Auth, domain hoặc production pricing; không chạy `initial_settings` vì script bật admission.

- Image đăng ký học thuật commit `67d601027b7e56d1b3af804c39385c464fb517af` đã publish tại `azureexperimente72.azurecr.io/nl2data-product`, manifest digest `sha256:347ef1676632310ca8ad7ef5220543bd8f680a84e349de060ebddb85ed19ea27`. Image chưa deploy; xóa theo quy trình teardown được owner phê duyệt.

### Phát hiện Azure Container Apps Express 10/12/2026

- `azure-experiment-env` trả `environmentMode=Express`. Lệnh tạo `nl2data-product` bằng Key Vault reference bị Azure từ chối `ExpressKeyVaultSecretsNotSupported`; kiểm tra sau đó không thấy Container App được tạo.
- Theo tài liệu Microsoft, Express không hỗ trợ Easy Auth, Key Vault references hoặc custom domain với TLS. Cần environment Container Apps workload profiles Consumption phù hợp để đáp ứng contract; đã hỏi owner về `nl2data-product-env`, chưa tạo khi chưa được phê duyệt. Không bật ingress hoặc bỏ qua xác thực.
- Product settings hiện chưa có row; truy vấn chỉ đọc xác nhận không có row bật admission. Image ACR giữ nguyên digest đã xác minh. DNS chính xác chỉ lấy từ Azure sau khi có app và hostname.

### D04–D08: trạng thái tích hợp 10/12/2026

- `nl2data-product-standard-env` là environment `WorkloadProfiles` mới; app `nl2data-product` đã tạo với một replica, Easy Auth Google cấu hình, ingress HTTPS. Identity boundary vẫn fail-closed; admission chưa bật. `nl2data-product-env` Express tạo nhầm đã yêu cầu xóa.
- Migration `0060_admission_limit` đã chạy sau backup product `/tmp/nl2data-product-before-0060-20261210.dump`; file tạm chưa restore thử hoặc lưu bền vững. Giới hạn lifetime 300 tính trong transaction khóa settings; admin chỉ có thể tăng. Initialization để admission đóng.
- T1 `5a91d60` có identity Financial riêng; T2 `0e68992` xác minh graph tương đương contract retrieval. Tích hợp identity và graph verifier nhưng chưa xác minh runtime Azure.
- Owner quy định aggregate cố định, tối thiểu 20 cá nhân, kiểm tra suy luận chéo. Chưa có tập aggregate được xây dựng và review; product SQL boundary từ chối toàn bộ SQL, không bật admission đến khi chính sách được thực thi đầy đủ.

### Cập nhật deployment và kiểm thử live

- App `nl2data-product` ở `nl2data-product-standard-env`, external HTTPS ingress; Google Easy Auth được bật với hành vi chưa xác thực `Return401`. Hai managed identity product và Financial được gắn. Revision mới nhất `nl2data-product--0000002` dùng image commit `0816c6b2e9f14e14c370f5654f132a9176f66c56`, digest `sha256:cf42c06e6708251c22e2d2a9023db521752797d00e8550052fd9252a99397405`; chưa healthy. Không coi metadata Easy Auth là kiểm chứng claim hoặc ingress trust.
- `nl2data.thuannp6.me` đã được Azure bind `SniEnabled` với managed certificate `mc-nl2data-produc-nl2data-thuannp6-0783`, provisioning `Succeeded`. TLS end-to-end, OAuth callback và Google bootstrap chưa xác minh.
- PostgreSQL product ở `0060_admission_limit`, chưa có settings row bật admission. Test quota cạnh tranh và idempotency trên PostgreSQL disposable passed; admin HTTP 2 passed; identity, request protection và guard 9 passed. T1 xác minh quyền Financial identity bằng SET ROLE, chưa xác minh bằng token runtime. T2 ghi graph tương đương retrieval nhưng raw payload lệch; chưa chạy verifier từ ACA.
- Các aggregate Financial theo chính sách owner chưa được xây dựng và review; product executor hiện từ chối SQL. Không bật admission hoặc khởi tạo pricing trước verified ADMIN bootstrap.
- Revision chưa ready; console log stream timeout và phép probe qua exec Azure trả cluster WebSocket 500. Các system event cho thấy Key Vault sync thành công, container exit và probe failure; chưa đủ bằng chứng xác định root cause. CNAME propagation chưa ổn định ở mọi resolver; không sửa DNS.

### Chẩn đoán startup T0, 10/12/2026

- Revision `0000002` đang `Activating`; container `nl2data` ở `CrashLoopBackOff`, sidecar `http-auth` chạy. System log ghi process exit code 3 sau khoảng 11 giây; startup probe cho tối đa 30 lần mỗi 5 giây sau delay 5 giây. Console traceback xác định `RunManager.open()` thất bại khi mở kết nối PostgreSQL với `psycopg.errors.ConnectionTimeout`. Đây không phải bằng chứng probe timeout hay lỗi TLS/identity; chúng chưa được xác minh end-to-end.
- Product app dùng client ID của `azure-experiment-api-mi`; Financial dùng client ID riêng của `nl2data-financial-mi`. Hai identity đều gắn vào app. Cấu hình database product không có password, đặt `sslmode=verify-full` và CA bundle; Financial cũng đặt `verify-full`. Key Vault sync trước đó thành công; chưa chứng minh runtime truy cập từng dependency.
- PostgreSQL `azure-experiment-pg-ea` public access enabled; firewall chỉ có `workstation-current-ip` và `aca-azure-experiment-api-01`. Tại thời điểm kiểm tra, không IP nào trong 161 IP outbound app được báo trùng hai rule. Đây là nguyên nhân mạng có căn cứ mạnh, cần kiểm chứng sau khi owner phê duyệt phương án firewall trên server dùng chung. Không dùng địa chỉ ingress environment làm outbound; không tự mở rule cho toàn Azure.
- HTTPS custom domain và hostname ACA đều phân giải tới `20.214.210.46` nhưng request từ môi trường kiểm tra timeout; chưa xác minh HTTPS end-to-end hoặc OAuth. Admission vẫn chưa được bật. T4 đang làm việc trên worktree riêng và chưa bàn giao commit.
- Environment `nl2data-product-standard-env` là `WorkloadProfiles` chỉ có profile `Consumption`; app cấu hình 0,5 vCPU, 1 GiB, min/max một replica. Express trước đó đã bị Azure từ chối Key Vault reference; environment này phục vụ Easy Auth, Key Vault và custom domain đã yêu cầu. Theo [Azure billing](https://learn.microsoft.com/en-us/azure/container-apps/billing), Consumption tính tài nguyên replica và request, free grant dùng chung subscription; Dedicated management charge còn có thể phát sinh từ tính năng riêng như private endpoint hoặc planned maintenance. Chưa đối chiếu hóa đơn thực tế hoặc xác nhận free grant còn lại. Revision cũ `t6zlmhm` vẫn active, báo hai replica và unhealthy; cần tính cả tài nguyên thực tế, không giả định chi phí chỉ một replica.

### Kết quả triển khai T0, 10/12/2026

- Owner cho phép tạm thời firewall rule `nl2data-product-temporary-azure-services` (`0.0.0.0`–`0.0.0.0`). Revision `0000002` tự khởi động thành công sau rule này, chứng minh đường PostgreSQL bị firewall chặn là nguyên nhân startup ban đầu. PostgreSQL vẫn bật Entra và tắt password auth; TLS `verify-full` không thay đổi. Rule áp dụng cho mọi khách hàng Azure và phải xóa trước khi bật admission.
- Tích hợp commit T4 `bbc0d6a` thành `425e39d`; xem [bàn giao Financial](t4-public-financial.md). Chạy test chọn lọc `tests/product/test_financial_guard.py`, `tests/sql/test_executor.py`, `tests/product/test_global_quota.py`: 9 passed, 6 skipped do thiếu fixture PostgreSQL. Bộ product rộng hơn bị treo và đã dừng; chưa coi là pass. Chưa provision public Financial production, chưa kiểm role thật hay quyền xuất bản.
- ACR Tasks trả `TasksOperationsNotAllowed`; build cục bộ từ commit tích hợp và publish vào ACR hiện có thành công. Revision `nl2data-product--0000003` đang `Healthy`, 100% traffic, image digest `sha256:098d188df7649dae95358ef0b453f2ed88d980d8f81e10f16cacc81d66e15cd2`. Rollout Single ban đầu bị revision cũ giữ advisory lock (`another run manager owns this database`); đã ngừng `0000002`, sau đó `0000003` tự startup thành công. Cần tính đến lock độc quyền trong các rollout sau.
- Easy Auth vẫn bật `Return401`, chỉ loại trừ `/`, `/product-assets/wireframe-common.js` và `/product-assets/login-wireframe.js`. Sau revision mới, cả ba đường này trả 200, `/api/me` và `/product/admin` trả 401, header principal giả trả 401. TLS custom domain hợp lệ; `/.auth/login/google` trả 302 tới `accounts.google.com` với callback canonical. Google login thật, claim, ingress trust, administrator bootstrap và dependency data plane chưa hoàn tất.
- Inventory resource group không có VNet hay NAT Gateway. IP outbound ACA có thể thay đổi; allowlist một IP đang quan sát không phải lời giải tin cậy. Phương án cố định hẹp cần thiết kế và phê duyệt riêng, ví dụ VNet/egress cố định và firewall chỉ cho IP đó hoặc private connectivity; có thể phát sinh tài nguyên và chi phí, chưa tạo. Xem [ACA networking](https://learn.microsoft.com/en-us/azure/container-apps/networking). Chưa bật admission, chưa chạy pricing hoặc settings.

### Xác minh đăng nhập administrator, 10/12/2026

- Chủ sở hữu đăng nhập Google; chẩn đoán tạm trên revision `0000004` xác nhận provider Google, subject và email dùng claim URI `nameidentifier` và `emailaddress`, còn `email_verified` hiện diện. Chẩn đoán chỉ ghi tên và số lượng claim, không ghi giá trị; đã loại khỏi image chạy hiện tại. Adapter chuẩn hóa hai tên URI này về contract nội bộ và vẫn từ chối email chưa xác minh, claim thiếu hoặc trùng, provider khác và principal giả.
- Trước bootstrap đã backup product vào `/tmp/nl2data-product-before-auth-bootstrap-20261210.dump` và kiểm tra `pg_restore --list`; chưa restore thử hay lưu bền vững. Kiểm thử identity 3 passed. Bộ kiểm thử request protection kết hợp bị treo và đã dừng, không tính là pass.
- Revision `nl2data-product--0000005` healthy, image digest `sha256:4894a10fdd5bd8365579be67c8d63b12c1b09b9f6f796d9fa62ea26c57acd933`. Log xác nhận `/api/me` và `/product/admin` trả 200; chủ sở hữu xác nhận được chuyển vào workspace Admin bằng phiên Google. Truy vấn read-only xác nhận một bootstrap marker, một bootstrap ADMIN active và một audit event; admission enabled có 0 hàng. Request ẩn danh và principal giả vẫn trả 401.
- Việc đăng nhập thành công không hoàn tất các cổng khác: firewall Azure services tạm thời còn hoạt động và phải xóa trước admission; bảo vệ Financial, runtime dependency, settings và pricing vẫn cần xác minh. Chưa xác nhận toàn bộ đường bypass ingress hoặc khôi phục backup thực tế.

### Khởi tạo production, 10/12/2026

- Đã backup product trước mỗi bước settings và pricing tại `/tmp/nl2data-product-before-settings-20261210.dump` và `/tmp/nl2data-product-before-pricing-20261210.dump`; archive listing đạt, chưa restore thử hoặc lưu bền vững. Dùng bootstrap ADMIN đã xác minh và các initializer hiện hành: settings lưu 30 credits, Baseline và Proposed, lifetime limit 300, admission vẫn `false`; hai price records thuộc `azure-global-standard-20261209-v1` đã được ghi cùng audit. Đọc lại thấy một user hiện có được cấp 30 credits. Admin service trả settings, usage và cost; HTTP settings/usage được kiểm thử với fixture, chưa kiểm tra trực quan trên trình duyệt production.
- Đã backup Financial đầy đủ tại `/tmp/nl2data-financial-before-public-release-20261210.dump`; restore thử trong PostgreSQL disposable không mạng thành công với tám bảng, chưa kiểm tra restore ACL hoặc lưu bền vững. Trước transaction, PUBLIC không có grant trên các bảng trong schema public; Financial identity không có membership hoặc quyền sở hữu relation. Đã provision bốn materialized view và thu hồi raw SELECT trực tiếp của `nl2data-financial-mi`. Kiểm chứng bằng `SET LOCAL ROLE`: bốn asset trả một ô mỗi asset; không có raw SELECT, raw write, CREATE, TEMP hay membership; truy cập bảng gốc bị từ chối. PUBLIC còn USAGE schema `public`, không đồng nghĩa quyền đọc bảng. Chưa kiểm lại bằng token managed identity thực sau transaction.
- Test PostgreSQL disposable: 4 passed gồm bootstrap/credits, năm worker chạy độc lập, run thứ sáu chờ khi năm worker bận, quota 300 cạnh tranh, và UI/API fixture; test HTTP settings/usage/cost riêng 1 passed. Chrome headless với identity và database synthetic xác nhận Settings hiển thị credit/admission/limit đúng và Usage khớp API. Projection và guard chọn lọc 5 passed, 3 skipped. Đây là fixture, không phải kiểm thử hiển thị bằng phiên production, năm run production hoặc live inference.
- T1 commit `45104a7` xác nhận Product MI PostgreSQL, Search và Gremlin readback thực; Financial MI trước provisioning vẫn đọc được raw. Sau phê duyệt có điều kiện của owner, kiểm kê compute subscription chỉ thấy Container App product gắn identity, không có session Financial đang dùng identity chung, source runtime nghiên cứu dùng Azure CLI credential và SQL không dùng MI này. Đã backup Financial sau provisioning tại `/tmp/nl2data-financial-before-connect-revoke-20261210.dump`, kiểm tra archive listing rồi chỉ thu hồi CONNECT `financial` trực tiếp của `azure-experiment-api-mi`. Catalog xác nhận product MI không CONNECT Financial nhưng vẫn CONNECT product, Financial MI CONNECT Financial nhưng không CONNECT product. Các grant bảng và membership khác giữ nguyên; chưa chứng minh consumer ngoài inventory không bị ảnh hưởng. T1 chưa xác minh lại bằng token MI thực sau thay đổi hoặc authenticated origin guard.
- Auto-review từ chối mở Python tương tác trong replica production vì quyền thao tác rộng hơn cần thiết, đề nghị kiểm tra one-shot chỉ đọc; không mở shell. Hai thử nghiệm one-shot kiểm tra MI không thực thi do lỗi độ dài URL hoặc cách Azure CLI tách argument, nên actual MI sau thay đổi chưa được xác minh; kiểm tra catalog không thay thế bằng chứng này.
- Theo phát hiện T1, image đã bổ sung canonical graph projection đã xác minh và physical schema. Revision `nl2data-product--0000006` healthy, image digest `sha256:056fea04f7b6e5309603bdcd5e5a399b716530a269180ca1b2407bdefb296477`. Graph verifier chạy one-shot chỉ đọc trên revision này: 143 vertices, 415 edges, 24 phép thử retrieval khớp contract; raw payload vẫn khác 12 K-ID như T2 đã ghi. Không gọi inference.
- T4 commit `b44adfa` mới là đề xuất NAT/VNet và environment mới, chưa phải giải pháp được triển khai hoặc kiểm chứng; nó mâu thuẫn hạn chế hiện hành không tạo thêm environment và cần owner phê duyệt chi phí/phạm vi nếu thay đổi. Rule `nl2data-product-temporary-azure-services` vẫn tồn tại. Không bật admission trước khi có giải pháp mạng được phê duyệt, xóa rule rộng và kiểm chứng lại kết nối cùng các gate còn thiếu.

### Theo dõi allowlist outbound

Owner đã duyệt thử các rule khớp chính xác pool outbound hiện tại; [ledger](production-firewall-allowlist.json) ghi inventory trước thay đổi, từng dải, tên rule và trạng thái. Không xóa hay sửa hai rule có sẵn. Sau cutover, chạy `python3 scripts/check_product_firewall_allowlist.py` bằng quyền Azure chỉ đọc sau mỗi deployment, scale hoặc bảo trì và định kỳ trong thời gian vận hành. Exit 0 yêu cầu các IP hiện tại được bao phủ chính xác, các rule trong ledger không thiếu hoặc bị sửa, không có rule trial ngoài ledger và không còn rule all-Azure; exit 1 hoặc 2 cần điều tra, không mở admission và không nới dải IP ngoài tập được Azure báo. Chưa thiết lập lịch giám sát hay cảnh báo tự động; kiểm tra định kỳ không bảo đảm tránh gián đoạn khi pool thay đổi giữa hai lần kiểm tra. Mọi cập nhật firewall và rollback tuân theo phê duyệt hiện hành và được ghi lại trong ledger.

### Checkpoint dừng theo yêu cầu owner, 10/12/2026

- Tạm dừng mọi thay đổi cấu hình production khi owner yêu cầu kiểm chứng chỉ đọc, sau đó yêu cầu dừng assignment. Controller `/tmp/nl2data-firewall-resume-sdk.py` PID `3976122` đã dừng; không có controller tạo rule đang chạy và không có log file riêng, output trước đó ở session `63122`. Không rollback các rule đã tạo.
- Kế hoạch có 118 rule cho 161 IP. Azure CLI/SDK xác nhận hoàn tất 27 rule; rule `nl2data-aca-20261210-028` hiện hữu với dải khớp ledger nhưng kết quả cuối của thao tác Azure đang dở khi controller dừng chưa xác nhận. Còn 90 rule chưa thử; chưa quan sát rule thất bại. Không xác định được từ metadata hiện có liệu Azure còn xử lý thao tác rule 028; activity log chưa trả kết quả. Rule all-Azure tạm và hai rule cũ vẫn hiện hữu. Ledger ghi `visible-unconfirmed` cho rule 028 và `paused-owner-read-only` cho thử nghiệm.
- Revision `nl2data-product--0000006` đang Healthy, 100% traffic. Settings, pricing, Financial aggregate và bằng chứng test được ghi ở trên; admission được đọc lại là `false`. Chưa xác minh sau thay đổi bằng token MI thực, chưa hoàn tất bảo vệ ingress/session và xác minh sau cutover; không bật admission.
- Để tiếp tục: trước tiên owner cần dỡ hạn chế chỉ đọc. Đối chiếu trạng thái cuối rule 028 với Azure, tập outbound và firewall/ledger; không giả định rule hiển thị đồng nghĩa thao tác hoàn tất. Xác minh rule cũ và all-Azure nguyên vẹn, tập IP không đổi và các rule trial khớp chính xác; nếu IP đổi, đánh giá lại/rollback theo phê duyệt thay vì mở rộng dải. Sau khi đối chiếu, cập nhật ledger về `creating` và tiếp tục bằng `/opt/az/bin/python3 /tmp/nl2data-firewall-resume-sdk.py` nếu script tạm còn tồn tại; script cần được review lại, không tự tiếp tục từ trạng thái paused. Ghi ledger và dừng nếu bất kỳ rule nào lỗi.
- Chỉ sau khi đủ 118 rule và xác minh quota/cấu hình, gỡ đúng rule all-Azure theo phê duyệt, đợi propagation và kiểm tra kết nối mới bằng cả hai MI thực; thất bại thì khôi phục cấu hình firewall trước đó và giữ admission đóng. Hoàn tất evidence T1, xác minh các gate dữ liệu và bảo vệ ingress; backup trước thay đổi settings, rồi chỉ bật admission sau khi mọi gate đạt. Không tạo networking resource trả phí hoặc environment mới theo quyền hiện tại.

### Origin guard với identity, 10/12/2026

- T1 commit `5b373692` xác minh bằng managed identity thực: Financial identity đọc bốn aggregate và bị từ chối raw; hai identity chỉ kết nối được database tương ứng; production settings/pricing đúng, admission tắt. Không chạy lại các kiểm chứng dependency này trong assignment origin guard.
- Kiểm thử origin hiện có: 2 passed; kiểm thử product dev với administrator synthetic và PostgreSQL disposable: 1 passed. Bản sao local của image đúng digest revision `0000006`, chạy không mạng và không ghi state, vượt ASGI test trên route settings thật: Origin sai, thiếu, `null` hoặc trùng trả 403 trước dependency; Origin hoặc Referer hợp lệ tới route với principal ADMIN synthetic và payload cố ý không hợp lệ trả 422. Thử đầu của harness dùng sai dependency override nên assertion thất bại; sửa harness và chạy lại đạt. Không thêm endpoint hay đổi cấu hình production.
- **Chưa đạt gate live:** fixture hoặc dependency override không chứng minh request của phiên Google thật đi qua Easy Auth và origin middleware production. Không có session test đã được ủy quyền cho agent; không lấy cookie owner, giả mạo principal qua ingress, hoặc bypass approval. Cần một cơ chế session test hợp lệ được phê duyệt để gửi request authenticated không làm thay đổi dữ liệu qua ingress, đối chiếu Origin hợp lệ và sai/thiếu, trước khi coi gate này đạt. Không can thiệp firewall controller và không bật admission.

### Tích hợp bảng kết quả, 10/12/2026

- Cherry-pick T3 `62ecf68` thành `fdd29bf2828e43bfc75a78e747a8d191066a0a55`; xem [bàn giao T3](../plans/reports/t3-261210-result-table-handoff.md). Test route UI 5 passed; Chrome headless với API fixture đạt phân trang 10 dòng, View all, cuộn trong modal, nhiều kích thước kết quả và cảnh báo kết quả không đầy đủ cho cả hai nhãn engine.
- Kiểm thử bổ sung dùng API và persistence product thực với PostgreSQL disposable và hai engine synthetic: mỗi engine tạo kết quả 35 dòng, UI hiển thị 10 dòng mỗi trang và 35 dòng trong modal. RunManager từ chối kết quả không đầy đủ, trả lỗi thay vì phát hành Answer; cảnh báo partial UI chỉ được kiểm tra bằng fixture. Không chạy inference trả phí.
- Test engine chọn lọc 5 passed, 1 skipped vì thiếu PostgreSQL; sau đó test lifecycle Proposed với PostgreSQL disposable đạt khi bổ sung requirement vào fixture model. Fixture gốc thất bại `failed_planner` vì thiếu requirement bắt buộc, chưa sửa test gốc. Đây là model synthetic, không phải xác minh inference production.
- Image immutable đã publish: `azureexperimente72.azurecr.io/nl2data-product@sha256:6badd83fc1575e3e412ff61f0f8390be76fdc8f334d8df9d61109abf1d365e34`, build từ `fdd29bf`; smoke offline đạt. Chưa deploy: T4 chưa xác nhận cutover thành công. Log T4 ghi 118/118 rule đã tạo nhưng rule all-Azure vẫn giữ. Revision `0000006` còn Healthy và 100% traffic; admission chưa được bật.
- Gate còn lại: T4 xác nhận bỏ rule rộng và kiểm tra kết nối mới bằng cả hai managed identity; deploy digest trên, kiểm tra revision, HTTPS, authentication, dependency và settings; kiểm chứng origin authenticated live hoặc owner chấp nhận rõ giới hạn này. Chỉ bật admission sau khi mọi gate bắt buộc đạt hoặc có chấp thuận giới hạn tương ứng. Khi rollout Single cần xử lý advisory lock của revision cũ như đã ghi ở trên; không can thiệp controller T4.

### Release production, 10/12/2026

- T4 commit `1a987b3` xác nhận cutover, xóa rule all-Azure và kết nối PostgreSQL mới bằng cả hai managed identity; sau deployment, checker chỉ đọc xác nhận 161 IP được bao phủ chính xác, đủ 118 rule, không có rule all-Azure. Ledger đã cập nhật. IP pool có thể thay đổi; cần chạy checker sau deployment, scale, maintenance và định kỳ như hướng dẫn ở trên.
- Revision `nl2data-product--0000007` Healthy, 100% traffic, chạy digest `sha256:6badd83fc1575e3e412ff61f0f8390be76fdc8f334d8df9d61109abf1d365e34`. Startup hoàn tất sau khi deactivate revision cũ để giải phóng advisory lock. HTTPS `/` và assets login trả 200, `/api/me` và `/product/admin` ẩn danh trả 401, header principal giả bị từ chối; Google login trả 302 tới Google. Owner xác nhận vào được Admin; log revision mới ghi `/api/me` và `/product/admin` trả 200. Trang hoàn tất Easy Auth có nút Return vẫn xuất hiện trong luồng đăng nhập hiện tại.
- Search và Gremlin dùng bằng chứng data-plane T1 trên cấu hình không đổi; verifier graph trên revision `0000006` đạt 143 vertices, 415 edges và 24 probe. T4 xác nhận hai MI kết nối PostgreSQL sau cutover; revision mới startup thành công. Kiểm tra role Financial chỉ đọc sau deployment xác nhận 0 raw SELECT/write, không CREATE/TEMP/membership, bốn aggregate đọc được; bằng chứng MI thực về isolation và quyền là kết quả T1 trước deployment. Không chạy inference production.
- Settings trước admission: 30 credits, limit 300, Baseline và Proposed, hai pricing record version `azure-global-standard-20261209-v1`; AdminService đọc settings/usage/cost thành công. RunManager dùng default 5 worker, đã có test PostgreSQL disposable. UI trong image trùng checksum với source đã kiểm thử ở mục trên. Origin synthetic trên image cuối đạt; hai lần đầu harness sai Python/PYTHONPATH, sửa cách chạy rồi đạt. Không kiểm chứng origin authenticated live; owner đã chấp nhận rõ giới hạn này và các kiểm soát origin không thay đổi.
- Backup trước admission `/tmp/nl2data-product-before-admission-20261210.dump` có danh mục `pg_restore --list` hợp lệ; chưa restore thử hoặc lưu bền vững. Sau các gate và chấp thuận giới hạn, dùng AdminService với bootstrap ADMIN đã xác minh để bật admission và ghi audit; đọc lại admission `true`, credits 30, limit 300, Baseline và Proposed. Owner thực hiện các câu hỏi production đầu tiên tại `https://nl2data.thuannp6.me/`.

### Chuyển hướng sau Google login, 10/12/2026

- Theo yêu cầu owner, commit `49429b2` thêm `post_login_redirect_uri=%2F` vào nút Google; sau callback trang chủ tiếp tục chuyển theo role ADMIN/USER. Không đổi cấu hình hay kiểm soát Easy Auth. Unit check JavaScript hai role và 5 test UI routes đạt; request ẩn danh tới Easy Auth trả Google 302 với return path đã truyền. Chưa xác minh toàn bộ callback bằng phiên Google thật sau thay đổi.
- Revision `nl2data-product--0000008` Healthy, 100% traffic, image `sha256:a8fb2dabfac026f6710d4cc07a4fec752bd42c4591164e3a7e71075ca5521d24`; login asset live chứa redirect mới, HTTPS `/` 200, API ẩn danh 401. Origin synthetic trên image này đạt; authenticated origin live vẫn chưa kiểm chứng như giới hạn đã được owner chấp nhận. Sau rollout checker firewall đạt; settings đọc lại admission `true`, 30 credits, limit 300, hai engine và hai pricing record. Không gọi inference.

### Release UX đã được T2 nghiệm thu, 10/12/2026

- T2 báo READY FOR RELEASE tại commit `1c18866e91e0d0c7a87ef6da2451886a324fa46f`; commit này là hậu duệ của code T0 `5c148daf7eda6b4139e406daa08c7eff68d07ffd`, diff chỉ thêm báo cáo Markdown. Chín UX gate và regression được T2 kiểm thử local/synthetic, không phải inference production.
- Build từ archive commit T2, publish ACR hiện có và deploy digest `sha256:180174ed22b637e133bc29f09edd925e5a1d731b6b67ae19fee176c65ff567c0`; revision `nl2data-product--0000009` Healthy, 100% traffic, log ghi startup hoàn tất. Revision cũ `0000008` đã deactivate để nhả advisory lock và là điểm rollback. Origin synthetic và canonical graph/catalog smoke test trên image đạt.
- HTTPS `/` và hai assets login trả 200; `/api/me` và `/product/admin` ẩn danh cùng principal giả trả 401; Google login trả 302 tới Google, login asset giữ redirect về app. Hai managed identity vẫn gắn và ingress HTTPS-only. Chủ sở hữu sẽ kiểm tra authenticated UX và câu hỏi production; authenticated origin live vẫn chưa được kiểm chứng như giới hạn đã chấp thuận trước đó.
- Product database đọc được sau deploy; admission `true`, 30 credits, limit 300, cả Baseline/Proposed và hai price records đúng version. Transaction chỉ đọc với Financial role cho thấy không raw SELECT/write, CREATE/TEMP hoặc membership, bốn aggregate đọc được. Bằng chứng token MI thực và Search/Gremlin data plane là từ lần kiểm T1/T4 trước deploy; chưa chạy lại truy vấn data plane từ replica `0000009`, nên không khẳng định kiểm chứng mới. Không gọi inference.
- Firewall checker sau deploy xác nhận đúng 161 outbound IP, đủ 118 rule và không có all-Azure rule. Pool có thể đổi; tiếp tục kiểm tra sau deploy/scale/maintenance và định kỳ như hướng dẫn ở trên. Không tạo tài nguyên Azure hay sửa production data/settings trong rollout.
