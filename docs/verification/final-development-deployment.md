# Triển khai revision Development cuối

Trạng thái: launcher đã chuẩn bị theo yêu cầu sanitized E0; confinement của process ứng dụng thật chưa được chứng thực. Không thực hiện các lệnh gọi model, restart hoặc deployment trong bước chuẩn bị. Không dùng `nl2eval`, không tạo Linux account, không chạy hai Run Manager cùng Application DB. Đây là quy trình owner thực hiện sau khi tích hợp, regression và kiểm chứng confinement hoàn tất; không cấp thêm quyền inference.

## Cổng trước triển khai

- Ghi revision cuối, fingerprint nguồn từ `app.main.source_fingerprint()`, index, model, profile, target, dataset và revision rollback đang chạy; chứng minh revision rollback khớp runtime trước khi dừng. Bảo đảm working tree không ảnh hưởng source fingerprint. Các revision và fingerprint sẽ do T0 ghi khi workers hoàn tất.
- E0 xác nhận **launcher và chính process ứng dụng cuối**, cùng UID, không chỉ namespace smoke test: không thể đọc private evaluator, credentials hoặc process/context riêng của evaluator; không thể thoát bằng inherited file descriptors, `/proc`, socket, Docker hoặc đường host khác; evaluator vẫn có thể gọi HTTP được phép. Dùng sentinel synthetic và kiểm tra âm tính thực tế từ process application có cùng sandbox, kèm log không chứa tài sản riêng. Thực hiện test ngược chiều theo threat model đã thống nhất. Chỉ owner/E0 xử lý tài sản evaluator; T0 chỉ nhận kết quả sanitized và cách gọi launcher.
- Confinement không được chặn các khả năng runtime cần thiết đã cấp: source, Application DB, Financial read-only, Azure CLI identity, Search, Cosmos, OpenAI và network. Kiểm tra cấu hình và smoke không tính inference trước; ghi lại giới hạn nếu thiếu quyền. Không thay identity, credential, data, database schema, index, secrets hoặc tài nguyên Azure.
- Owner giữ môi trường runtime hiện hành trong terminal tin cậy, không bật shell tracing. Xác minh biến DB, biến xác thực PostgreSQL riêng như `PGPASSWORD` hoặc `PGPASSFILE`, endpoint, search index, graph và credentials có sẵn **bằng kiểm tra hiện diện**, không xuất giá trị. Nếu runtime hiện tại chạy trong subshell và terminal cha không giữ credential, nạp lại theo cơ chế hiện hành trước khi dừng; không ghi credential ra tệp hoặc lệnh. Không giả định process cũ có thể cấp credential sau khi đã dừng.

## Chuẩn bị source và rollback

Sau khi T0 công bố revision, owner đặt `FINAL_REV` và `ROLLBACK_REV` là hai full commit SHA đã xác minh. Dùng thư mục riêng, không phải worktree, với `umask 077`. Hai archive dùng lockfile và source tương ứng; không chạy migration, ingestion hoặc provisioning. Virtualenv hiện tại phải khớp lockfile của cả hai revision.

```bash
cd ~/development/nl2data-azure
umask 077
APP_VENV="$PWD/.venv"
: "${FINAL_REV:?cần SHA cuối}" "${ROLLBACK_REV:?cần SHA runtime cũ}"
FINAL_DIR=$(mktemp -d /tmp/nl2data-final.XXXXXXXX)
ROLLBACK_DIR=$(mktemp -d /tmp/nl2data-rollback.XXXXXXXX)
git archive "$FINAL_REV" | tar -x -C "$FINAL_DIR"
git archive "$ROLLBACK_REV" | tar -x -C "$ROLLBACK_DIR"
cmp uv.lock "$FINAL_DIR/uv.lock"
cmp uv.lock "$ROLLBACK_DIR/uv.lock"
```

Trong mỗi archive, chạy Python của virtualenv hiện tại để tính fingerprint mà không tạo virtualenv mới hoặc tải package: `(cd "$FINAL_DIR" && "$APP_VENV/bin/python" -c 'from app.main import source_fingerprint; print(source_fingerprint())')`. Thay `FINAL_DIR` bằng `ROLLBACK_DIR` cho archive rollback và so sánh với giá trị đã ghi. Không dùng archive cũ chỉ vì tên thư mục giống revision đang chạy. Không thay đổi biến index giữa final và rollback nếu deployment hiện tại dùng cùng index. Giữ hai thư mục đến khi owner kết thúc rollback window.

## Chuyển process và rollback

E0 đã cung cấp yêu cầu sanitized. Launcher `scripts/final_app_launcher.py` tạo mount namespace theo allowlist, PID và IPC namespace riêng; chỉ bind source archive, virtualenv, Python runtime, CA/DNS, Azure CLI/config ứng dụng và password file PostgreSQL. Nó lấy biến runtime từ process cũ vào bộ nhớ trước khi dừng, không ghi hay in credentials, đóng file descriptor không cần thiết và từ chối chạy nếu process cũ còn tồn tại. Namespace import smoke chỉ chứng minh ứng dụng có thể import; chưa chứng nhận isolation của process đang chạy. Không expose source archive, Azure config hoặc password file chứa tài sản evaluator. E0/owner kiểm từng bind và process sau launch theo handoff.

Trong terminal owner, đặt `APP_PID` là PID uvicorn hiện tại; `APP_AZURE_CONFIG` là thư mục Azure CLI đang phục vụ ứng dụng; `APP_PGPASS` là password file host hiện hành. Đường dẫn là cấu hình owner, không ghi vào Git; giữ chúng cho rollback. Dùng source từ archive đã kiểm fingerprint. Chạy lệnh sau **trước khi dừng app cũ**, sau đó dừng app cũ từ terminal quản lý riêng và chỉ nhấn Enter khi nó đã thoát:

```bash
cd ~/development/nl2data-azure
: "${APP_PID:?cần PID uvicorn}" "${APP_AZURE_CONFIG:?cần Azure config}" "${APP_PGPASS:?cần PostgreSQL password file}"
.venv/bin/python scripts/final_app_launcher.py --runtime-pid "$APP_PID" \
  --source "$FINAL_DIR" --venv "$APP_VENV" \
  --azure-config "$APP_AZURE_CONFIG" --pgpass "$APP_PGPASS"
```

Không chạy trực tiếp Uvicorn hoặc bật process thứ hai. Kiểm process cuối và mỗi helper theo handoff E0: UID, PID/mount namespaces, mounts, file descriptors, `/proc`, sockets, network broker, các bản sao/alias và HTTP read-only; kiểm index, profile và fingerprint. Owner/E0 phải xác nhận không có unconfined cùng UID có thể làm data broker trước Formal. Nếu một kiểm tra thất bại, không chạy Formal.

Nếu process mới đã chạy nhưng cần rollback, đặt `APP_PID` là PID uvicorn mới, chạy cùng lệnh trên với `--source "$ROLLBACK_DIR"` trước khi dừng process mới, sau đó xác minh process rollback và fingerprint. Nếu process mới không khởi động hoặc đã thoát thì launcher không thể khôi phục cấu hình từ `/proc`; owner phải nạp lại credential theo cơ chế hiện hành và dùng launcher tương đương đã xác minh. Không xóa archive hoặc password file, không sửa dữ liệu để rollback. Không giả định rollback hoàn tất chỉ vì HTTP đáp ứng.

## Probe live do owner chạy sau khi được phép

Suite `final` có tối đa 12 initial runs và hai continuations, cùng tối đa bốn model calls cho Validator trực tiếp; retriever mới có thể gọi Search/embedding nhiều hơn mỗi need, vì vậy giới hạn attempts và chi phí thực tế cần kiểm riêng trước khi cho phép. Dùng thư mục riêng mode 700 vì output chứa SQL và kết quả engineering. Cùng model, index, profile và Financial snapshot; kiểm tra fingerprint của từng run. Không dùng probe làm điểm Development.

```bash
cd ~/development/nl2data-azure
umask 077
PROBE_DIR=$(mktemp -d /tmp/nl2data-final-probes.XXXXXXXX)
# APP_PID là PID Uvicorn đã triển khai; APP_AZURE_CONFIG và APP_PGPASS là host paths.
.venv/bin/python scripts/final_app_launcher.py --runtime-pid "$APP_PID" \
  --source "$FINAL_DIR" --venv "$APP_VENV" --azure-config "$APP_AZURE_CONFIG" \
  --pgpass "$APP_PGPASS" --probe http --output-dir "$PROBE_DIR"
.venv/bin/python scripts/final_app_launcher.py --runtime-pid "$APP_PID" \
  --source "$FINAL_DIR" --venv "$APP_VENV" --azure-config "$APP_AZURE_CONFIG" \
  --pgpass "$APP_PGPASS" --probe validator --output-dir "$PROBE_DIR"
```

Mỗi probe chạy trong namespace riêng theo cùng allowlist; E0/owner vẫn phải xác minh process helper thực tế và không có broker cùng UID trước khi dùng. Oracle synthetic độc lập, không coi Validator ACCEPT là oracle; kiểm clarification, continuation, mapping và dependency context, selected/delivered, output type, false reject, empty results và correction có phát sinh. Suite bao gồm control, date type, clarification hai lượt, peer exclusion, đếm nhóm lặp và mapping standing order. Oracle date-type của suite cuối dùng cả ngoại lệ snapshot K002; oracle lịch sử Round 2 chỉ dùng VYDAJ nên không đủ làm căn cứ kết luận rows sai. Oracle nhóm lặp hiện trả 0 rows trên snapshot: không coi probe này là kiểm chứng phân biệt hai phép đếm; dùng fixture synthetic có ít nhất ba dòng cùng nhóm để kiểm chứng. Kiểm riêng context retrieval, false rejection và correction thực tế khi không tự phát sinh trong probe. Giữ mọi failure, usage unknown và latency, không cherry-pick. Chỉ sau regression và live probes đạt, E0 thực hiện một Development Round 3 đủ 30 case cho mỗi engine theo điều kiện đã chấp nhận.
