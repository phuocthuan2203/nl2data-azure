# T0 — terminalization và điều kiện release

**GO có điều kiện cho five-question Development acceptance:** regression offline/PostgreSQL đạt và các cổng vận hành dưới đây phải được owner/E0 hoàn thành trước triển khai. Đây không phải phép triển khai, cho phép inference, hoặc xác nhận runtime live. Nếu bất kỳ cổng nào không đạt, giữ NO-GO.

## Phát hiện và sửa chữa

- PostgreSQL application DB thực tế không có server-side `lock_timeout`, `statement_timeout` hay `idle_in_transaction_session_timeout` mặc định; kết thúc span/usage và terminalization có thể chờ row lock vô hạn. Runtime nay đặt pool acquisition 5 giây, connect 5 giây, lock 3 giây, statement 10 giây, idle transaction 15 giây. Test giữ row lock thật trên PostgreSQL disposable xác nhận lưu evidence lỗi trong cận, thay vì chờ vô hạn. Đây là cận từng thao tác, không phải cam kết wall-clock tổng khi mạng/OS/DB hỏng.
- Gremlin built-in trước đó không đặt read/write timeout. Client nay đặt cả hai là 30 giây; test WebSocket local cố ý không phản hồi xác nhận read timeout của driver. Async cancellation không giết thread đồng bộ; kết nối, driver pool, custom factory, DNS và lỗi mạng vẫn có thể trì hoãn thread. Factory khác phải được owner xác minh riêng.
- Model có tối đa hai attempt, timeout tối đa 30 giây/attempt và giới hạn theo deadline còn lại; Search transport tối đa hai attempt transient, socket timeout tối đa 30 giây và bốn slot, thread đã chạy giữ slot đến khi kết thúc. Credential acquisition và vòng đời thread không được khẳng định có cùng timeout socket. Gremlin `asyncio.to_thread` trả cancellation cho workflow nhưng thread bên dưới có thể tiếp tục. SQL Financial có `asyncio.timeout` tối đa 20 giây theo profile, server `statement_timeout` trong transaction và transaction read-only; kết nối mạng bất thường vẫn có thể không cho phép xác định kết quả.
- Deadline của manager là 120 giây/processing segment; test PostgreSQL có timeout, model cancellation, evidence `unknown`, span terminal và engine nuốt cancellation ngắn rồi trả trễ. Result sau deadline không được chấp nhận; candidate, span và usage không ghi sau terminal. Code không thể buộc coroutine hoặc thread tùy ý dừng; trường hợp deliberately uncooperative vô hạn không đại diện kết quả provider thông thường, nhưng vẫn là giới hạn có thật khi dependency không đáp ứng cancellation. Khi DB không thể ghi terminal state thì không khẳng định terminalization thành công.

## HOLD và reconciliation

Điều kiện lỗi DB, lock, pool, timeout, HTTP disconnect hoặc thiếu terminal evidence không tự chứng minh failure hay chưa phát sinh usage. Evaluator phải HOLD và không gửi lại submission hay clarification; lưu journal và run ID nếu biết, không chuyển payload evaluator riêng cho engineering. Khi service sẵn sàng, đối chiếu public poll, evidence và result; nếu vẫn QUEUED/PROCESSING, thiếu run ID hoặc evidence không nhất quán, tiếp tục HOLD và báo owner. Owner kiểm tra trạng thái bền vững bằng kênh được phép và quyết định recovery; không tự tạo run mới. Quy định đầy đủ tại [hợp đồng vận hành](../../docs/01-shared-contracts.md). Các timeout application DB được truyền trong libpq `options`; owner phải xác nhận runtime không dựa vào URL `options`/`PGOPTIONS` cho cấu hình bắt buộc khác.

## Bằng chứng

Test giả lập và PostgreSQL disposable không gọi provider, không dùng benchmark hoặc evaluator. Row-lock contention thật, cancellation model, span/usage terminal, post-terminal rejection, timeout và kết quả engine trễ được kiểm tra; không thử failure của Azure thật. Database test được backup trước schema/data change. Focused suite đạt **34 test**, local Gremlin read-timeout đạt **1 test**; regression tích hợp cuối đạt **294 test, 0 lỗi, 11 bỏ qua**, hai cảnh báo deprecation upstream. Các test live và snapshot không được cấp tiếp tục bỏ qua. Ruff và `git diff --check` đạt.

SHA-256 source `source_fingerprint()`: `2c103a0eec77a2d3df56fdb7d9a9323a9404faad1add1a09dd238783d7f79632`.

| Prompt | SHA-256 |
|---|---|
| Baseline direct | `13d8426991baa4ae0b08915e34b9abc7ea02bb7a81fafdb8a6a19bbf1a83c0df` |
| Interpreter | `fe5458ee22cfee746d07962a8e4821e312562d7de5ab9d8e9c400737e225916e` |
| Planner | `c5fa0b6096583b3d51871a79de8197783ab5a1aa0cbd03004391450080e90ac4` |
| Validator | `166bdd057ed572489196c3a2c8b7fe0dee770f7ed5c5a80ed56472cf0d6bf54f` |
| Profile tổng hợp khi bật Proposed | `30a26a0130b39c59d739b125e97eae644999eae5ee1152dbc626114754fd5edb` |

## Cổng và lệnh do owner thực hiện

Owner/E0 phải xác nhận confinement của process thật, client factory Gremlin, các timeout/runtime và fingerprint qua evidence, quyền provider, runtime credentials, revision rollback khớp process đang chạy, và journal/HOLD trước khi triển khai. Quy trình chuẩn bị archive và xác minh rollback ở [hướng dẫn triển khai](../../docs/verification/final-development-deployment.md); `FINAL_REV` là SHA commit bàn giao, `ROLLBACK_REV` do owner đối chiếu với process hiện tại. Không đoán PID, rollback SHA hoặc credentials. Trong terminal tin cậy, sau khi chuẩn bị `FINAL_DIR`, `ROLLBACK_DIR`, `APP_VENV`, `APP_PID`, `APP_AZURE_CONFIG`, `APP_PGPASS`, chạy launcher final trước khi dừng process cũ:

```bash
cd ~/development/nl2data-azure
.venv/bin/python scripts/final_app_launcher.py --runtime-pid "$APP_PID" \
  --source "$FINAL_DIR" --venv "$APP_VENV" \
  --azure-config "$APP_AZURE_CONFIG" --pgpass "$APP_PGPASS"
```

Để rollback khi process mới đang chạy, đặt `APP_PID` thành PID mới và chạy:

```bash
cd ~/development/nl2data-azure
.venv/bin/python scripts/final_app_launcher.py --runtime-pid "$APP_PID" \
  --source "$ROLLBACK_DIR" --venv "$APP_VENV" \
  --azure-config "$APP_AZURE_CONFIG" --pgpass "$APP_PGPASS"
```

Làm theo prompt launcher và kiểm fingerprint/confinement sau chuyển đổi. Nếu process mới đã thoát, owner phải khôi phục cấu hình theo hướng dẫn thay vì giả định launcher đọc được process đã chết. Không chạy các lệnh này trước khi các cổng được xác nhận.
