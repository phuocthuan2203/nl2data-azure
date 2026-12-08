# Triển khai revision Development cuối

Trạng thái: chuẩn bị; chưa có revision cuối hay launcher confinement được E0 xác minh. Không thực hiện các lệnh gọi model, restart hoặc deployment trong bước chuẩn bị. Không dùng `nl2eval`, không tạo Linux account, không chạy hai Run Manager cùng Application DB. Đây là quy trình owner thực hiện sau khi tích hợp, regression và kiểm chứng confinement hoàn tất; không cấp thêm quyền inference.

## Cổng trước triển khai

- Ghi revision cuối, fingerprint nguồn từ `app.main.source_fingerprint()`, index, model, profile, target, dataset và revision rollback đang chạy; chứng minh revision rollback khớp runtime trước khi dừng. Bảo đảm working tree không ảnh hưởng source fingerprint. Các revision và fingerprint sẽ do T0 ghi khi workers hoàn tất.
- E0 xác nhận **launcher và chính process ứng dụng cuối**, cùng UID, không chỉ namespace smoke test: không thể đọc private evaluator, credentials hoặc process/context riêng của evaluator; không thể thoát bằng inherited file descriptors, `/proc`, socket, Docker hoặc đường host khác; evaluator vẫn có thể gọi HTTP được phép. Dùng sentinel synthetic và kiểm tra âm tính thực tế từ process application có cùng sandbox, kèm log không chứa tài sản riêng. Thực hiện test ngược chiều theo threat model đã thống nhất. Chỉ owner/E0 xử lý tài sản evaluator; T0 chỉ nhận kết quả sanitized và cách gọi launcher.
- Confinement không được chặn các khả năng runtime cần thiết đã cấp: source, Application DB, Financial read-only, Azure CLI identity, Search, Cosmos, OpenAI và network. Kiểm tra cấu hình và smoke không tính inference trước; ghi lại giới hạn nếu thiếu quyền. Không thay identity, credential, data, database schema, index, secrets hoặc tài nguyên Azure.
- Owner giữ môi trường runtime hiện hành trong terminal tin cậy, không bật shell tracing. Xác minh biến DB, biến xác thực PostgreSQL riêng như `PGPASSWORD` hoặc `PGPASSFILE`, endpoint, search index, graph và credentials có sẵn **bằng kiểm tra hiện diện**, không xuất giá trị. Nếu runtime hiện tại chạy trong subshell và terminal cha không giữ credential, nạp lại theo cơ chế hiện hành trước khi dừng; không ghi credential ra tệp hoặc lệnh. Không giả định process cũ có thể cấp credential sau khi đã dừng.

## Chuẩn bị source và rollback

Sau khi T0 công bố revision, owner đặt `FINAL_REV` và `ROLLBACK_REV` là hai full commit SHA đã xác minh. Dùng thư mục riêng, không phải worktree, với `umask 077`. Hai archive phải dùng lockfile và source tương ứng; không chạy migration, ingestion hoặc provisioning.

```bash
cd ~/development/nl2data-azure
umask 077
: "${FINAL_REV:?cần SHA cuối}" "${ROLLBACK_REV:?cần SHA runtime cũ}"
FINAL_DIR=$(mktemp -d /tmp/nl2data-final.XXXXXXXX)
ROLLBACK_DIR=$(mktemp -d /tmp/nl2data-rollback.XXXXXXXX)
git archive "$FINAL_REV" | tar -x -C "$FINAL_DIR"
git archive "$ROLLBACK_REV" | tar -x -C "$ROLLBACK_DIR"
(cd "$FINAL_DIR" && uv sync --locked)
(cd "$ROLLBACK_DIR" && uv sync --locked)
```

Trong mỗi archive dùng `uv run --locked python -c 'from app.main import source_fingerprint; print(source_fingerprint())'` và so sánh với giá trị đã ghi. Không dùng archive cũ chỉ vì tên thư mục giống revision đang chạy. Không thay đổi biến index giữa final và rollback nếu deployment hiện tại dùng cùng index. Giữ hai thư mục đến khi owner kết thúc rollback window.

## Chuyển process và rollback

**Chặn cho đến khi E0 cung cấp launcher được kiểm chứng.** Khi có launcher, owner dùng chính môi trường runtime hiện hành, dừng process cũ có kiểm soát, xác nhận không còn process cũ, rồi chạy từ `FINAL_DIR` qua launcher E0 để process ứng dụng thực sự chịu confinement. Lệnh ứng dụng bên trong launcher là:

```bash
uv run --locked uvicorn app.main:create_app --factory --host 127.0.0.1 --port 18710
```

Không chạy trực tiếp lệnh này thay cho launcher. Launcher phải kế thừa credential hợp lệ mà không ghi hoặc in giá trị và phải fail closed nếu confinement không áp dụng. T0 sẽ bổ sung lệnh wrapper chính xác sau khi E0 cung cấp interface và bằng chứng. Kiểm HTTP, đối chiếu runtime fingerprint/index/profile và negative access của process cuối trước khi cho phép live probe. Nếu start hoặc xác minh thất bại, dừng process mới và chạy revision rollback từ `ROLLBACK_DIR` bằng cùng launcher và môi trường đã xác minh; kiểm fingerprint và HTTP. Không sửa dữ liệu để rollback.

## Probe live do owner chạy sau khi được phép

Suite `final` có tối đa 12 initial runs và hai continuations, cùng tối đa bốn model calls cho Validator trực tiếp; retriever mới có thể gọi Search/embedding nhiều hơn mỗi need, vì vậy giới hạn attempts và chi phí thực tế cần kiểm riêng trước khi cho phép. Dùng thư mục riêng mode 700 vì output chứa SQL và kết quả engineering. Cùng model, index, profile và Financial snapshot; kiểm tra fingerprint của từng run. Không dùng probe làm điểm Development.

```bash
cd ~/development/nl2data-azure
umask 077
PROBE_DIR=$(mktemp -d /tmp/nl2data-final-probes.XXXXXXXX)
curl -fsS http://127.0.0.1:18710/ >/dev/null
uv run --locked python tools/round2/probe.py --execute --suite final --profile evaluation --output "$PROBE_DIR/http.json"
uv run --locked python tools/round2/validator_probe.py --execute --output "$PROBE_DIR/validator.json"
```

Oracle synthetic độc lập, không coi Validator ACCEPT là oracle; kiểm clarification, continuation, mapping và dependency context, selected/delivered, output type, false reject, empty results và correction có phát sinh. Suite bao gồm control, date type, clarification hai lượt, peer exclusion, đếm nhóm lặp và mapping standing order. Oracle date-type của suite cuối dùng cả ngoại lệ snapshot K002; oracle lịch sử Round 2 chỉ dùng VYDAJ nên không đủ làm căn cứ kết luận rows sai. Oracle nhóm lặp hiện trả 0 rows trên snapshot: không coi probe này là kiểm chứng phân biệt hai phép đếm; dùng fixture synthetic có ít nhất ba dòng cùng nhóm để kiểm chứng. Kiểm riêng context retrieval, false rejection và correction thực tế khi không tự phát sinh trong probe. Giữ mọi failure, usage unknown và latency, không cherry-pick. Chỉ sau regression và live probes đạt, E0 thực hiện một Development Round 3 đủ 30 case cho mỗi engine theo điều kiện đã chấp nhận.
