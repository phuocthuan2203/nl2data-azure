# Tích hợp và kiểm chứng Development Round 2

Bộ probe gồm [HTTP và SQL oracle độc lập](../../tools/round2/probe.py), [Validator và correction](../../tools/round2/validator_probe.py), cùng các fixture offline trong `tests/test_foundation_recovery.py` và `tests/proposed/test_correction.py`. Các câu hỏi là probe kỹ thuật tạo riêng, dùng database Financial do engineering quản lý; không dùng câu hỏi, dữ liệu riêng hay oracle của evaluator. `probe.py` chạy cả hai engine, tối đa 16 run và hai lượt tiếp tục; `validator_probe.py` gọi trực tiếp tối đa bốn model call cho candidate sai, candidate đúng, correction và revalidation. Scripted model tests chỉ kiểm tra đường nối, không chứng minh model suy luận đúng. Các probe live có chi phí; ghi cả lỗi, retry và usage unknown.

Bảng bao phủ đã khử trùng lặp:

| Nhóm | Probe | Đối chứng/oracle |
|---|---|---|
| Chọn knowledge, mã nghiệp vụ | `grounded-code` | SQL đếm status B độc lập; kiểm tra trace retrieval và nội dung mapping |
| Entity, relationship | `relationship` | `count(DISTINCT account_id)` |
| Cohort, denominator | `denominator` | Tỷ lệ gộp B trên A+B, làm tròn độc lập |
| NULL, ordering, kiểu | `null-order`, `ties`, `date-type` | Oracle SQL có NULL filter, tie-break và `date` |
| Classification, clarification | `control-count`, `ambiguous-district` | Đối chứng answer; kiểm tra câu hỏi clarification và câu trả lời sau reply |
| Validator, correction | `validator_probe.py` | Candidate D sai và B đúng dùng cùng schema/codebook; đối chiếu kết quả B độc lập và đọc predicate SQL sửa |
| Delivery | Mọi answer của `probe.py` | Kiểm tra toàn bộ typed rows, completeness và selected/delivered reference; xem preview và web |

Bộ classification chi tiết còn ở [classification probes](../../tests/proposed/classification-probes.json); chúng là catalog, không tự chạy trên live model. Các trường hợp dependency quá budget, REVISE và correction được phủ bằng fixture offline. Probe trực tiếp Validator kiểm tra semantic và correction trên một tình huống; nó không thay thế kiểm tra end-to-end correction nếu không có run thật nào phát sinh correction. Không xem Validator ACCEPT như oracle. Ghi rõ false acceptance, false rejection, lỗi model và case không thể kiểm chứng; không sửa điểm Round 1.

## Quy trình owner

Chạy dưới Linux user `thuannp6` trong hai terminal tin cậy, không bật shell tracing. Cả hai terminal cần cùng cấu hình runtime hiện hành: `NL2DATA_APP_DATABASE_URL`, `NL2DATA_FINANCIAL_CONNINFO` read-only, `AZURE_OPENAI_ENDPOINT`, `AZURE_SEARCH_ENDPOINT`, `NL2DATA_SEARCH_MODE=hybrid`, `NL2DATA_GRAPH_MODE=cosmos`, `NL2DATA_GREMLIN_CLIENT_FACTORY` và cấu hình Cosmos đang dùng. Nạp credential bằng cơ chế hiện có của owner; không đưa credential vào lệnh, output hay Git. Các lệnh dưới dùng cùng database và model cho trước/sau. Không chạy đồng thời hai Run Manager trên cùng Application DB.

Trong terminal A, chuẩn bị nguồn lịch sử; đây là `git archive`, không phải worktree. Phải giữ index cũ `nl2data-financial-v1` để rollback. Nếu process cũ đang chạy đúng revision và cấu hình cũ, giữ nó cho bước trước/sau; nếu không, dừng process cũ theo cách owner đang quản lý rồi khởi động bản archive như sau:

```bash
cd ~/development/nl2data-azure
umask 077
export R2_DIR=/tmp/nl2data-round2-owner
mkdir -p "$R2_DIR/old"
git archive 3c2096e7304c1fca647addc8b17b8515f7db95af | tar -x -C "$R2_DIR/old"
cd "$R2_DIR/old"
export AZURE_SEARCH_INDEX=nl2data-financial-v1
uv sync --locked
uv run --locked uvicorn app.main:create_app --factory --host 127.0.0.1 --port 18710
```

Trong terminal B, dùng cùng biến runtime. Kiểm tra process và chạy trước, không khởi động process khác đồng thời:

```bash
cd ~/development/nl2data-azure
export R2_DIR=/tmp/nl2data-round2-owner
curl -fsS http://127.0.0.1:18710/ >/dev/null
uv run --locked python tools/round2/probe.py --execute --output "$R2_DIR/before.json"
(cd "$R2_DIR/old" && PYTHONPATH=. uv run --locked python "$HOME/development/nl2data-azure/tools/round2/validator_probe.py" --execute --output "$R2_DIR/validator-before.json")
```

Kiểm `profile.runtime.source_sha256` và `search_index` trong `before.json` so với revision/index cũ; fingerprint Round 1 đã ghi là `e5285278e313af790297402ede6f43bc3c83fd4c596a6a53da132ccd6538950d` cho 54 run, sáu run còn lại dùng fingerprint khác. Lần chạy archive phải được ghi riêng, không gộp thành kết quả Round 1. `GET /` chỉ chứng minh HTTP đáp ứng; probe xác minh đường model, retrieval, SQL và delivery. Nếu run fail, giữ evidence, không tự tính là pass.

Chuẩn bị index thay thế trong terminal B, trong khi process cũ vẫn dùng index cũ. Chọn tên chưa tồn tại dưới đây; công cụ ingestion dùng Azure CLI identity hiện có, tạo embedding từ **toàn bộ 79 content hiện tại**, không tái sử dụng vector không có provenance. Có tối đa 121 embedding attempt, gồm hai query vector/hybrid; công cụ có ledger và pacing. Chạy lại cùng ledger để tiếp tục, không xóa ledger khi gặp lỗi. Công cụ kiểm readback 79 document, filter và lexical/vector/hybrid; nó từ chối ghi đè document không khớp.

```bash
cd ~/development/nl2data-azure
export AZURE_SEARCH_INDEX=nl2data-financial-r2
export NL2DATA_SEARCH_LEDGER="$R2_DIR/search-r2-ledger.json"
uv run --locked python -m app.integrations.search.tool schema "$AZURE_SEARCH_INDEX" > "$R2_DIR/search-r2-schema.json"
az rest --method post --resource https://search.azure.com --url "${AZURE_SEARCH_ENDPOINT}/indexes?api-version=2025-09-01" --body @"$R2_DIR/search-r2-schema.json" > "$R2_DIR/search-r2-create.json"
uv run --locked python -m app.integrations.search.live
```

Chỉ khi ingestion/readback hoàn tất, dừng process lịch sử trong terminal A bằng Ctrl+C. Trong terminal A, giữ các biến runtime như trên, chọn index mới và khởi động revision tích hợp đã commit:

```bash
cd ~/development/nl2data-azure
export AZURE_SEARCH_INDEX=nl2data-financial-r2
uv sync --locked
uv run --locked uvicorn app.main:create_app --factory --host 127.0.0.1 --port 18710
```

Trong terminal B, xác minh HTTP rồi chạy cùng suite và thu thập evidence mới:

```bash
cd ~/development/nl2data-azure
curl -fsS http://127.0.0.1:18710/ >/dev/null
uv run --locked python tools/round2/probe.py --execute --output "$R2_DIR/after.json"
uv run --locked python tools/round2/validator_probe.py --execute --output "$R2_DIR/validator-after.json"
```

So sánh từng probe, status, kết quả SQL, kiểu, hành vi clarification, trace retrieval/validation/correction, response và usage giữa `before.json` và `after.json`. Kiểm câu clarification bằng mắt và xác minh SQL correction dùng mapping B; đối chiếu `profile.runtime.source_sha256`, index, graph mode, model, profile và dataset của từng run. Nếu cấu hình hoặc dataset khác nhau, báo sự khác biệt, không gán chênh lệch hoàn toàn cho revision. Mỗi bộ JSON giữ kết quả từng run ngay sau khi hoàn tất; bảo vệ thư mục vì chứa SQL, nội dung kết quả và trace.

Rollback: dừng process mới bằng Ctrl+C, trở lại `$R2_DIR/old`, đặt `AZURE_SEARCH_INDEX=nl2data-financial-v1` và chạy lại chính lệnh Uvicorn lịch sử ở trên với cấu hình runtime cũ. Không xóa hoặc ghi đè index cũ, database hoặc ledger. Không cần migration để chuyển giữa hai revision này. Đây là thủ tục owner; chưa có index, restart hay live probe nào được thực hiện trong phiên tích hợp.
