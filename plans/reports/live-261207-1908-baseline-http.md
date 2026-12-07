# WP-05-LIVE: Baseline qua HTTP thật

Ngày 07/12/2026. Tích hợp `5fcf9a2` vào nhánh `feature/wp-04-knowledge` bằng merge `3b3c53f`; giữ commit Search `6631778`. Không merge develop/main, không thay Azure resource, auth hay shared application wiring. Snapshot Financial cục bộ được xác minh hash cả 8 bảng, 1.079.680 dòng. Search dùng index `nl2data-financial-v1` đã readback 79/79 tại [bằng chứng WP-04](live-261207-1804-financial-complete.md), không re-embed hoặc re-ingest.

## Runtime thực tế

- HTTP: `uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port 18719`, owner `local-development`, engine `baseline`, profile `interactive` version 1; graph `disabled`, search `hybrid`.
- Application PostgreSQL riêng: `postgresql+psycopg://postgres@127.0.0.1:55489/nl2data_app`, container `nl2data-wp05-live-app-db`, PostgreSQL 14.12, local trust. Backup database rỗng `/tmp/nl2data-app-before-migration.dump` trong container trước Alembic migration. Container và backup không bền khi container bị xóa.
- Financial: `host=127.0.0.1 port=32771 dbname=financial user=financial_runtime`, container `nl2data-wp03-financial`, kết nối role read-only. Snapshot được đối chiếu bởi `data/financial/dataset/verify-snapshot.py`.
- `AZURE_OPENAI_ENDPOINT=https://azure-experiment-ai.cognitiveservices.azure.com`; deployment/model chat `gpt-4.1-mini`, embedding `text-embedding-3-small`, 1536 chiều; Azure CLI Entra, không có API key trong cấu hình.
- `AZURE_SEARCH_ENDPOINT=https://azure-experiment-search.search.windows.net`; `AZURE_SEARCH_INDEX=nl2data-financial-v1`; Search API `2025-09-01`, native hybrid, vector candidates 50, tối đa 10 documents và 4.000 token business knowledge. Release `i1-financial-v1`, target `financial`; SQL timeout 20 giây, processing timeout 60 giây, tối đa 3 clarification, 0 correction. SDK và adapter cấu hình một attempt.

## Kết quả HTTP synthetic

| Run | Question và hành vi | Retrieval | SQL và typed result |
|---|---|---|---|
| `6da8362e-3634-48b4-a4e0-6ccecace5584` | “How many accounts are in the database?” → ANSWER | K074, K059, K072 | `SELECT COUNT(*) AS number_of_accounts FROM public.account;` → int8 **4500**, đủ 1 dòng |
| `8f3d0c31-681d-4676-8357-49488c4b252c` | “How many clients are account owners according to the account disposition role?” → ANSWER | K104, chứa dependency K005 định nghĩa `disp.type = OWNER` | `SELECT COUNT(DISTINCT client_id) AS num_account_owners FROM public.disp WHERE type = 'OWNER';` → int8 **4500**, đủ 1 dòng |
| `f696709c-3b38-49f5-9dce-ab5ba18fc724` | “How many loans were issued in the year I have in mind? Please ask which year before computing.” → CLARIFY “Please specify the year you have in mind for the loans issued.”; reply `1995` → ANSWER cùng run | K095 cho cả hai lượt | `SELECT COUNT(*) AS loans_issued_in_1995 FROM public.loan WHERE EXTRACT(YEAR FROM date) = 1995;` → int8 **90**, đủ 1 dòng |

Mỗi kết quả trên được giao qua `GET /api/runs/{run_id}/result`, với `is_complete=true`; các giá trị được đối chiếu bằng SELECT read-only độc lập trên snapshot. Cả bốn lượt xử lý thành công đều dùng hybrid retrieval và một model call chính mỗi lượt, không dùng graph, validator, correction hay schema-only fallback. Mỗi retrieval ghi `token_budget` là giới hạn đã chạm. Prompt version `ab54bb25017de68cb3c470d6347e5aaf456e0281fc5915536f6c694d69ca4c06`. Retrieval span có model embedding span con và usage cùng run; mỗi lượt có chat usage. Sau khi restart HTTP process, poll/result/evidence của run clarification vẫn trả 200 và evidence có 4 usage records.

## Lỗi và giới hạn đã quan sát

Run `c505bf0d-41d1-408e-b856-ad62889e0574`, question “How many were there in 1995?”, trả `FAILED`, `outcome_reason=ValidationError`, terminal action null. Hybrid retrieval thành công với K031, K034; embedding và chat usage đều success; baseline span lỗi trước khi có `decision` event. Nhánh xử lý sau chat gọi `Decision.model_validate_json`; response content không được cấu hình lưu, nên không đủ bằng chứng để xác định nội dung model hoặc nguyên nhân validation cụ thể. Đây là lỗi có thể tái hiện bằng HTTP request đã ghi, chưa xác định tính ổn định qua nhiều lần. Không thay wiring để che lỗi.

Evidence retrieval lưu knowledge IDs và `token_budget` nhưng không lưu retrieval query, score hay provenance trong trace, dù adapter trả chúng; do đó trace chưa đáp ứng đầy đủ các trường evidence tại NFR-03. K104 và dependency được đối chiếu từ canonical projection đã xác minh với readback index; không suy ra rằng provenance/score được lưu trong Application DB. `implementation_version` trong model span hiện là `unknown`. Các giới hạn này cần chủ sở hữu shared integration xử lý; không sửa shared wiring đồng thời với T4.

## Usage và kiểm thử

Tổng cộng **5 chat calls** (`gpt-4.1-mini`: 29.204 input, 185 output token) và **5 embedding input** (`text-embedding-3-small`: 91 input token), gồm cả run thất bại; không retry. Cost chưa cấu hình pricing và chưa đối chiếu billing. Không truy cập private evaluation, benchmark hay evaluator.

`uv run --group dev pytest -q`: 78 passed, 31 skipped; `uv run ruff check .`: passed. `WP05_TEST_PORT=55489 uv run --group dev pytest -q tests/baseline/test_baseline.py`: 2 passed sau khi tạo PostgreSQL fixture riêng và backup database rỗng trước schema. Lần chạy fixture đầu thất bại vì thiếu database/role fixture trên port riêng; sau khi tạo fixture và phân quyền read-only thì đạt. Test fixture kiểm clarification, refusal, SQL failure không correction, typed delivery và evidence; không thay thế live results. Không thực hiện BT-09 development evaluation vì nằm ngoài assignment.
