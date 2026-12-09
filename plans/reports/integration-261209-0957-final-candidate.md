# T0 — kiểm chứng tích hợp sau R3

## Quyết định

**NO-GO cho Development acceptance lúc này.** Candidate đã qua regression offline và PostgreSQL với provider giả lập, nhưng chưa chứng minh được terminalization có cận với coroutine không hợp tác hoặc lưu evidence bị treo; các span có thể chưa kết thúc trong các tình huống đó. E0/owner cũng chưa chứng thực confinement của process ứng dụng thật, runtime đang chạy và revision rollback. Không triển khai hay restart trong assignment này. Hành động tiếp theo: engineering xử lý hoặc chứng minh các cận này; owner/E0 xác nhận các cổng triển khai trước khi đưa ra quyết định mới.

## Tích hợp và kiểm chứng

T1 giữ Baseline direct, không thêm Planner/Validator; T2 chuyển knowledge và provenance qua retrieval; T4 chuyển intent, câu hỏi gốc và clarification cho T3; Planner inventory đi qua Validator và correction; candidate, validation, SQL result và delivered result được đối chiếu bằng fixture độc lập. Validator scripted có thể xác nhận sai semantic: structural checks không chứng minh chất lượng LLM thực.

Đã tái hiện Planner trả inventory rỗng nhưng Validator đánh giá một mục không liên quan và chọn candidate. Planner runtime thật nay từ chối PROCEED rỗng tại `StructuredAgent`; dữ liệu board cũ vẫn đọc được. Custom Planner truyền trực tiếp vào orchestrator có thể bỏ qua kiểm tra này; đó là giới hạn của injection interface, không phải đường runtime mặc định. Inventory không rỗng không chứng minh inventory đầy đủ.

Đã xác nhận candidate, span và usage có thể được ghi sau terminal; persistence nay khóa run cùng transaction và từ chối các ghi đó sau COMPLETED/FAILED. PostgreSQL kiểm chứng cancellation của model, attempt `unknown`, span đã đóng và không cho ghi usage sau terminal. Không suy rằng mọi đường persistence tổng quát hoặc coroutine không hợp tác đã có cận. Không suy token hay chi phí từ attempt không có response.

Public HTTP với hai engine, graph fixture và Cosmos transport giả lập xác nhận profile v2, 120 giây, Search index giả lập, fingerprint schema/prompt/source, routing, Search transport concurrency 4, graph Search concurrency 4 và tối đa hai Search attempt ở WAITING và terminal. Test PostgreSQL có continuation, duration, linkage, retry, concurrent evidence, timeout và mất response sau commit. Create-run không có idempotency key: nếu response mất và không biết run ID, evaluator phải hold, giữ journal và đối soát qua kênh được phép; không tự replay. Abandon replay safeguard thuộc evaluator độc lập. Không thực hiện live inference, truy cập evaluator, benchmark hoặc ứng dụng đang chạy.

Regression cuối dùng virtualenv hiện có, worktree làm import source và PostgreSQL disposable: **292 đạt, 0 lỗi, 11 bỏ qua**, hai cảnh báo deprecation dependency. Suite gồm persistence, delayed-provider, HTTP hai engine, public lifecycle, các test T1–T4 và PostgreSQL executor với role read-only trên dữ liệu tự tạo. Test cần Financial snapshot thật, provider live hoặc database fixture khác được bỏ qua. Ruff `check app tests` và `git diff --check` đạt. Riêng suite HTTP PostgreSQL đạt 1 test; full-system HTTP đạt 3 test; persistence/delayed đạt 14 test trước khi bổ sung test cancellation mới, test đó sau đó đạt và đã nằm trong regression cuối. Các database disposable được backup trước schema/data change; không dùng database ứng dụng.

## Fingerprint candidate

Các SHA-256 dưới đây tính từ source hiện tại, không phải chứng thực runtime đang triển khai:

| Thành phần | SHA-256 |
|---|---|
| Source `source_fingerprint()` | `fa01e19007f3edbfb36db80a10a588598a24f30fe74ad7fd6fd649c700a7d586` |
| Schema | `d7090630779e33f9a7d1388bf63bb01c1fb57737ade768f91458989f4faf2d7b` |
| Baseline direct prompt | `13d8426991baa4ae0b08915e34b9abc7ea02bb7a81fafdb8a6a19bbf1a83c0df` |
| Interpreter prompt | `fe5458ee22cfee746d07962a8e4821e312562d7de5ab9d8e9c400737e225916e` |
| Planner prompt | `c5fa0b6096583b3d51871a79de8197783ab5a1aa0cbd03004391450080e90ac4` |
| Validator prompt | `166bdd057ed572489196c3a2c8b7fe0dee770f7ed5c5a80ed56472cf0d6bf54f` |
| Profile prompt khi bật Proposed | `30a26a0130b39c59d739b125e97eae644999eae5ee1152dbc626114754fd5edb` |

Runtime evaluation dự kiến: 120 giây/segment, 1 clarification, tối đa 2 correction Proposed, model tối đa 2 attempt và 30 giây/attempt, Search tối đa 2 attempt với lỗi transient đã phân loại, Search transport concurrency 4 và 30 giây/request, graph Search concurrency 4, SQL 20 giây, queue 100, concurrency 5. Search mode/index, graph mode/factory và fingerprint thực tế phải đọc lại từ evidence của process owner triển khai; không suy từ test giả lập. Giá và billing thực tế không được cấu hình hoặc xác minh.

## Triển khai và rollback do owner thực hiện

Chỉ sau khi giải quyết NO-GO và được phép triển khai, dùng đúng quy trình [triển khai Development](../../docs/verification/final-development-deployment.md): owner xác định `FINAL_REV` là SHA candidate đã công bố, `ROLLBACK_REV` là SHA **đã đối chiếu với process hiện tại**, `APP_PID`, `APP_AZURE_CONFIG`, `APP_PGPASS`; không bật shell tracing. Chuẩn bị archive, kiểm lockfile và source fingerprint theo tài liệu đó; E0 kiểm process thực và đường truy cập trước khi dừng process cũ. Không phỏng đoán SHA rollback hay PID. Sau khi chuẩn bị, owner chạy launcher bằng source final:

```bash
cd ~/development/nl2data-azure
.venv/bin/python scripts/final_app_launcher.py --runtime-pid "$APP_PID" \
  --source "$FINAL_DIR" --venv "$APP_VENV" \
  --azure-config "$APP_AZURE_CONFIG" --pgpass "$APP_PGPASS"
```

Để rollback khi process mới đang chạy, owner đặt `APP_PID` là PID process mới, rồi chạy cùng lệnh với source rollback đã kiểm:

```bash
cd ~/development/nl2data-azure
.venv/bin/python scripts/final_app_launcher.py --runtime-pid "$APP_PID" \
  --source "$ROLLBACK_DIR" --venv "$APP_VENV" \
  --azure-config "$APP_AZURE_CONFIG" --pgpass "$APP_PGPASS"
```

Chỉ dừng process cũ theo chỉ dẫn launcher; xác minh fingerprint và confinement sau chuyển đổi. Nếu process mới đã thoát, launcher không thể lấy cấu hình từ PID đó; owner dùng quy trình khôi phục cấu hình tin cậy trong tài liệu. Không sử dụng lệnh này khi các cổng NO-GO chưa giải quyết.
