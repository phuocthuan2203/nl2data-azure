# Candidate cuối sau R3

**GO có điều kiện cho acceptance năm câu hỏi**, sau khi owner xác minh confinement, runtime và cấu hình timeout bên dưới. Đây là candidate offline, chưa được triển khai hoặc kiểm chứng với dịch vụ thật. Không freeze hay chạy Formal I1 trước khi acceptance và các cổng owner đạt.

## Quyết định và phân tích

| Ưu tiên | Bằng chứng và quyết định | Trade-off |
|---|---|---|
| Deadline | Diagnostic trước ghi graph retrieval 40,369 giây, 100 graph call thành công và run thất bại ở 59,525 giây. Evaluation v2 đặt 120 giây mỗi processing segment cho cả hai engine. | Có thêm thời gian cho correction; có thể tăng latency và chi phí. Không bảo đảm mọi run hoàn tất. |
| Search | Một diagnostic trước ghi lỗi transport, còn diagnostic trực tiếp qua sáu request thành công. Thêm tối đa hai attempt cho lỗi transient phân loại rõ, chờ 0,25 giây, có tính deadline; không retry 401/403 hay request/response không hợp lệ. Failure cuối vẫn làm retrieval thất bại. | Retry có thể tăng request và latency. Không thêm connection pool; credential vẫn được lấy cho mỗi attempt. |
| Graph | Một run có 100 thao tác từ xa; cache hiện tại đã tránh lặp vertex/traversal trong từng retrieval. Giữ nguyên traversal, ranking, coverage, budget và concurrency Search bốn. | Latency graph vẫn có thể lớn. Batching cần xác minh Cosmos và semantics, được hoãn theo quyết định owner. |
| Workflow | Review Baseline và Proposed cùng các fixture synthetic không cung cấp bằng chứng mới để sửa prompt hay nới validation. Failure, clarification và refusal vẫn tách biệt. | Không suy lỗi ngữ nghĩa theo câu hỏi từ aggregate; chưa chứng minh chất lượng trên câu hỏi riêng. |

R3 thuộc revision cũ; các lower bound và kết quả lịch sử không được thay đổi. Không có benchmark, evaluator, inference trả phí hoặc provider live được truy cập trong bước này.

## Runtime và fingerprint

- Candidate application commit: `116c2cf17fe14a9b3f66e047a8ca0dbf5c3fa9c7`.
- `source_sha256`: `502986be4b20894e4c22637abdf9776f62cf9861986530c4b20f2fff3f36c844`, đã đối chiếu archive commit.
- Prompt fingerprint tổng hai engine: `ed0861286097b5323776a06a8f117b84aec0162be79176620c541af57a9e4213`.
- `evaluation` version `2`: 120 giây/segment; tối đa một clarification và hai correction Proposed; `gpt-4.1-mini`, hybrid Search, Cosmos Gremlin, index `nl2data-financial-r2`; model tối đa 30 giây/attempt và hai attempt, Search tối đa 30 giây/attempt và hai attempt, SQL 20 giây. Graph client không có timeout riêng. Profile khác vẫn 60 giây.
- Public evidence chứa attempt Search đã lọc và runtime snapshot chứa giới hạn retry. Cancellation không trả partial retrieval; thread transport đã bắt đầu giữ slot đến khi kết thúc.

## Kiểm chứng

Full suite với môi trường không có cấu hình provider live và PostgreSQL disposable: **250 passed, 24 skipped**, hai cảnh báo deprecation. Các skip gồm những fixture cần database/role riêng cho SQL read-only, lifecycle/HTTP tích hợp khác hoặc Azure opt-in; không coi chúng là đã kiểm chứng. Ruff và `git diff --check` đạt.

PostgreSQL `wp01_test` riêng: 11 test persistence đạt, gồm concurrent Search evidence, lỗi và cancellation. Synthetic delayed workflows với PostgreSQL evidence: hai test đạt; lần đầu một test thất bại vì fixture dùng parent span không tồn tại, đã sửa fixture và chạy lại đạt. SQL trong delayed workflow dùng executor synthetic; chưa có kiểm thử mới end-to-end với SQL executor và role read-only thật. Database gốc và `wp01_test` được backup trước thay đổi; backup nằm trong `/tmp/nl2data-post-r3-backup.zURA8hIq`. Owner quản lý vòng đời instance và credential file đã cấp.

Full suite ban đầu trong sandbox bị ngắt vì thread shutdown treo; chương trình `asyncio.to_thread` tối thiểu tái hiện vấn đề. Suite sau chạy ngoài hạn chế đó với môi trường rỗng và chỉ kết nối PostgreSQL disposable đã cấp. Một phép đo synthetic ban đầu bị dừng vì delay của một request vượt giới hạn transport; không dùng kết quả đó.

So sánh có kiểm soát dùng cùng fixture, request retrieval đầu trễ 20 giây rồi thất bại transient, retry, mỗi model stage trễ 12 giây và Proposed có một correction. Không gọi provider thật:

| Engine | Deadline | Thời gian thực | Kết quả |
|---|---:|---:|---|
| Baseline | 60 giây | 32,323 giây | COMPLETED |
| Baseline | 120 giây | 32,323 giây | COMPLETED |
| Proposed | 60 giây | 60,004 giây | hết deadline |
| Proposed | 120 giây | 80,416 giây | COMPLETED; hai planning và hai validation |

Phép đo chỉ chứng minh tác động deadline đối với workload synthetic này, không phải cải thiện tốc độ hay dự báo latency thực tế. Thời gian chờ queue, persistence, cancellation và biến thiên provider thật có thể khác.

## Owner triển khai và rollback

Trước khi chuyển process, owner/E0 phải hoàn thành các cổng confinement, bảo đảm runtime credential khả dụng theo cơ chế hiện hành, xác minh revision rollback và fingerprint runtime, port, index, database, lockfile và môi trường theo [quy trình triển khai](../../docs/verification/final-development-deployment.md). Không in credential, không chạy hai Run Manager đồng thời, không migration hoặc provision. Trong terminal owner tin cậy:

```bash
cd ~/development/nl2data-azure
umask 077
FINAL_REV=116c2cf17fe14a9b3f66e047a8ca0dbf5c3fa9c7
ROLLBACK_REV=047364cc41e507f1914233dbfc4b65c789e432b3
APP_VENV="$PWD/.venv"
FINAL_DIR=$(mktemp -d /tmp/nl2data-final.XXXXXXXX)
ROLLBACK_DIR=$(mktemp -d /tmp/nl2data-rollback.XXXXXXXX)
git archive "$FINAL_REV" | tar -x -C "$FINAL_DIR"
git archive "$ROLLBACK_REV" | tar -x -C "$ROLLBACK_DIR"
cmp uv.lock "$FINAL_DIR/uv.lock"
cmp uv.lock "$ROLLBACK_DIR/uv.lock"
(cd "$FINAL_DIR" && "$APP_VENV/bin/python" -c 'from app.main import source_fingerprint; print(source_fingerprint())')
(cd "$ROLLBACK_DIR" && "$APP_VENV/bin/python" -c 'from app.main import source_fingerprint; print(source_fingerprint())')
```

Đối chiếu fingerprint final với giá trị trên và rollback với evidence của runtime đang chạy. Owner đặt `APP_PID` là PID uvicorn đã xác minh, `APP_AZURE_CONFIG` và `APP_PGPASS` là đường dẫn cấu hình host được phép. Chạy launcher trước khi dừng process cũ; sau khi process cũ đã thoát, nhấn Enter theo hướng dẫn launcher:

```bash
: "${APP_PID:?}" "${APP_AZURE_CONFIG:?}" "${APP_PGPASS:?}"
.venv/bin/python scripts/final_app_launcher.py --runtime-pid "$APP_PID" \
  --source "$FINAL_DIR" --venv "$APP_VENV" \
  --azure-config "$APP_AZURE_CONFIG" --pgpass "$APP_PGPASS"
```

Để rollback khi process candidate vẫn đang chạy, đặt `APP_PID` thành PID candidate và chạy trước khi dừng process đó:

```bash
.venv/bin/python scripts/final_app_launcher.py --runtime-pid "$APP_PID" \
  --source "$ROLLBACK_DIR" --venv "$APP_VENV" \
  --azure-config "$APP_AZURE_CONFIG" --pgpass "$APP_PGPASS"
```

Nếu candidate đã thoát, launcher không thể lấy runtime configuration từ process; owner khôi phục theo hướng dẫn owner. Sau mỗi chuyển đổi, xác minh fingerprint, profile và isolation của process thực tế trước khi sử dụng.

## Cổng acceptance và rủi ro

Evaluator phải hỗ trợ polling/chờ hơn 120 giây **mỗi processing segment**, cộng thời gian queue, truyền tải và lưu evidence; clarification WAITING không nằm trong 120 giây và continuation có segment mới. Kiểm tra timeout client, timeout HTTP/proxy, retry polling, freeze snapshot `evaluation` v2 và fingerprint cho **cả hai engine** trước năm câu hỏi. Không đổi scoring, dataset hoặc chọn lại case. Giữ budget inference đã được owner cấp; retry Search không thay query nhưng có thể phát sinh thêm request.

Graph và credential acquisition vẫn có thể kéo dài; synchronous Search/Gremlin có thể tiếp tục trong thread sau cancellation. Không có live test candidate hay kiểm thử mới với SQL role read-only thật; acceptance là kiểm chứng tiếp theo, không phải bằng chứng sẵn có. Owner/E0 chịu trách nhiệm xác minh isolation và khả năng rollback trước khi cho phép chạy.
