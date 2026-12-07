# Work Board

Chỉ phiên điều phối hoặc tích hợp được chỉ định cập nhật board. Nguồn phụ thuộc và acceptance là [kế hoạch triển khai](implementation-plan.md); quy trình và nghĩa trạng thái tại [hướng dẫn vận hành](README.md). Trạng thái được cập nhật theo bằng chứng commit và kiểm thử.

## Chuẩn bị P4

| Hoạt động | Trạng thái | Bằng chứng hoặc việc còn lại |
|---|---|---|
| P4.1 Kế hoạch triển khai | Hoàn tất | Commit `bdd9646`; kế hoạch được chấp nhận. |
| P4.2 Operating model | Hoàn tất trong thay đổi này | Hướng dẫn, board, quy tắc và templates; commit ghi trong Git history. |
| P4.3 / P4.6 Kiểm chứng CLI | Chưa thực hiện | Kiểm chứng capability theo assignment tiếp theo; không giả định tự phục hồi. |
| Nhánh và worktree triển khai | Một phần | `develop` được tạo từ `main` tại `27630ef`; assignment WP-00 dùng workspace hiện tại, chưa tạo worktree bổ sung. |

## Triển khai P5

### PRE-EVAL-01

Đã triển khai nguyên tắc clarification tổng quát và trang tổng hợp usage/duration dựa trên evidence hiện có; regression offline PostgreSQL synthetic trên feature và merge `c9a013f` đều đạt 164 passed, 2 Azure smoke skipped; Ruff và `git diff --check` đạt. Lần chạy đầu có một lỗi fixture do `wp072_test` chưa migration; sau khi khởi tạo database synthetic riêng, test và toàn suite chạy lại đạt. Kiểm thử fixture không chứng minh chất lượng quyết định Interpreter. Live trên revision mới và development evaluation chưa thực hiện; các điều kiện evaluator độc lập vẫn áp dụng.

### UAT-INTEGRATION-01

Owner UAT yêu cầu accounting knowledge dùng chung, lựa chọn context bảo toàn dependency, validation ngữ nghĩa có evidence và usage/duration đầy đủ hơn. Ba thay đổi đã tích hợp tại `3454f04`, `bc54aa1` và `fb1103e`; quyết định DEC-01–03 nằm trong [thiết kế](../docs/00-project-design.md) và [contract](../docs/01-shared-contracts.md). Kiểm chứng tích hợp synthetic và các giới hạn được ghi tại [báo cáo](../plans/reports/integration-261207-2038-uat-integration.md).

Chưa chuyển ứng dụng owner sang revision mới hoặc chạy lại live; cần owner thực hiện và xác minh cả hai engine. Owner đã xác nhận isolation evaluator trong threat model user thông thường; xác thực Codex, contract synthetic và readiness độc lập vẫn cần hoàn tất trước development evaluation. WP-09.3–09.5 chưa hoàn thành. Không suy ra accuracy từ fixture.

Ready cho phép bắt đầu phần độc lập, không khẳng định live integration đã sẵn sàng. Owner đã xác minh isolation E6 trong threat model user thông thường; các yêu cầu session, context và quyền cho công việc evaluator vẫn phải được duy trì. Không suy ra các điều kiện E khác đã đạt. Wave 1 đã tích hợp vào `develop`; Verified ghi nhận kiểm thử local, chưa thay thế acceptance tích hợp hoặc live.

| Work Item | Trạng thái | Worker | Branch / workspace | Bằng chứng | Blocker hoặc kiểm chứng còn lại |
|---|---|---|---|---|---|
| WP-00.1 | Done | P4.5-P4.6-WP00 | develop | `48b81d9`; Python 3.13.14, `uv sync --locked`, smoke cục bộ thành công. | Không cần Azure. |
| WP-00.2 | Done | P4.5-P4.6-WP00 | develop | `6c6def4`; 6 contract tests, Ruff; contract `1.0.0` trong `app/contracts/`. | Consumer và adapter thật kiểm chứng tại WP tương ứng; không cần Azure cho WP-00. |
| WP-01.1 | Verified | W1-INTEGRATION | develop | Persistence tích hợp; migration, typed round-trip và recorder trên PostgreSQL local đạt. | Chưa xác nhận live Azure. |
| WP-01.2 | Verified | W1-INTEGRATION | develop | Run Manager tích hợp; lifecycle, concurrency, recovery trên PostgreSQL local đạt. | Chưa xác nhận mạng/recovery Azure và consumer thật. |
| WP-02.1 | Verified | W1-INTEGRATION | develop | Adapter tích hợp; test fake và handoff worker ghi smoke model/embedding thật. | Cần acceptance trong đường runtime tích hợp; không suy Azure từ fixture. |
| WP-02.2 | Verified | W1-INTEGRATION | develop | Recorder và Store tích hợp; span/usage, idempotency và lỗi persistence kiểm tra PostgreSQL local. | Cần FT-10 trong runtime live và consumer thật. |
| WP-03.1 | Verified | W1-INTEGRATION | develop | Snapshot local đã kiểm 8 bảng, 1.079.680 dòng và hash; role runtime riêng. | Azure provisioning/import và kiểm chứng live ngoài assignment. |
| WP-03.2 | Verified | W1-INTEGRATION | develop | SQL Executor tích hợp; test PostgreSQL thật trên snapshot local đạt. | Cần kiểm chứng Azure và tích hợp runtime live. |
| WP-04.1 | Verified | W1-INTEGRATION | develop | Projection 79 K-ID, hash và fixture test tích hợp local. | Cần đối chiếu acceptance KT-01–02 đầy đủ với projection graph. |
| WP-04.2 | Verified | WP-10-LIVE-WIRING | develop | Merge Search `8cab7f2` chứa `6631778`; readback canonical 79/79 và smoke hybrid được ghi tại [báo cáo](../plans/reports/live-261207-1804-financial-complete.md). | Cần acceptance trong runtime mới; không suy chất lượng benchmark từ smoke. |
| WP-05.1 | Verified | W7-FINAL-UI-HANDOFF | develop | Baseline HTTP hybrid thật trả 4.500 account, 4.500 owner và 90 loan sau clarification, theo [báo cáo](../plans/reports/live-261207-1908-baseline-http.md). | Acceptance đầy đủ còn lại. |
| WP-05.2 | Verified | W2-INTEGRATION-BASELINE | develop | Composer và Run Manager giao result cùng transaction; test PostgreSQL local. | Cần kiểm chứng live đầy đủ. |
| WP-06.1 | Verified | W4-INTEGRATION | develop | Merge `76ff65f`; projection graph và document cùng canonical release, test local. | Acceptance equivalence và graph thực theo kế hoạch. |
| WP-06.2 | Verified | W7-FINAL-UI-HANDOFF | develop | Owner báo ingestion/readback 143 vertex, 415 edge; factory tại [bàn giao](../plans/reports/live-261207-1937-wp06-owner-handoff.md). | Agent chưa kiểm log gốc; acceptance WP-06 chưa đầy đủ. |
| WP-06.3 | Verified | W7-FINAL-UI-HANDOFF | develop | Owner báo Search-graph retrieval và K060 → K012 → K002 live; xem [bàn giao](../plans/reports/live-261207-1937-wp06-owner-handoff.md). | Coverage chưa xác minh; KT-03–07 chưa nghiệm thu đầy đủ. |
| WP-07.1 | Verified | W4-INTEGRATION | develop | Merge `cd7fc51`; MAF, Proposed và graph fixture nối runtime. | Cần kiểm chứng live đầy đủ. |
| WP-07.2 | Verified | W4-INTEGRATION | develop | Validator độc lập, correction và evidence qua HTTP/PostgreSQL fixture. | Cần nghiệm thu trong runtime live. |
| WP-07.3 | Verified | W4-INTEGRATION | develop | Shared composer/manager, clarification/resume, quota, typed delivery và graph fixture được kiểm local. | Chưa kiểm graph/Search live hoặc MS-04. |
| WP-08.1 | Verified | WP-10-LIVE-WIRING | develop | Evidence API thêm selected SQL/candidate/result, delivered link, profile và lọc trường công khai; test owner và PostgreSQL. | Cần xác thực production và acceptance đầy đủ. |
| WP-08.2 | Verified | WP-10-LIVE-WIRING | develop | UI hiển thị SQL, knowledge, validation/correction, usage và lỗi; test HTTP synthetic. | Cần owner thử UI với cả hai dịch vụ live và phân quyền production. |
| WP-09.1 | Ready | — | — | Owner xác nhận isolation E6 cho user thông thường; [báo cáo](../plans/reports/2026-12-07-eval-env-01.md). | Xác thực Codex, contract synthetic và readiness evaluator chưa hoàn tất; không chống root hoặc Docker administrator. |
| WP-09.2 | Pending | — | — | — | Chờ Start: WP-09.1, WP-00.2; tích hợp: WP-08.1. Kiểm chứng E/live theo kế hoạch. |
| WP-09.3 | Pending | — | — | — | Chờ Start: WP-09.2, WP-10.2; tích hợp: WP-10.3. Kiểm chứng E/live theo kế hoạch. |
| WP-09.4 | Pending | — | — | — | Chờ Start: WP-09.3; tích hợp: —. Kiểm chứng E/live theo kế hoạch. |
| WP-09.5 | Pending | — | — | — | Chờ Start: WP-09.4; tích hợp: —. Kiểm chứng E/live theo kế hoạch. |
| WP-10.1 | In Progress | W2-INTEGRATION-BASELINE | develop | HTTP schema-only: Azure OpenAI, SQL trên snapshot local, evidence PostgreSQL; một chat request. | Chưa có PostgreSQL Azure và acceptance live đầy đủ. |
| WP-10.2 | In Progress | W7-FINAL-UI-HANDOFF | develop | Merge `749ccd5`; lỗi structured output được chẩn đoán, sửa và kiểm HTTP; retrieval evidence được bổ sung theo [báo cáo](../plans/reports/live-261207-1922-baseline-final-fix.md). | Cần acceptance đầy đủ; một lần thử không bảo đảm tính ổn định model. |
| WP-10.3 | In Progress | W7-FINAL-UI-HANDOFF | develop | Merge `2822ba1`; owner báo graph readback và Search-graph live, runtime `owner-live` nối hai engine. | Owner cần smoke Proposed end-to-end; coverage và acceptance PT/KT chưa đầy đủ. |
| WP-10.4 | Ready | — | — | — | Start: WP-00.2 đã hoàn tất; tích hợp: WP-10.2, WP-10.3. Kiểm chứng E/live theo kế hoạch. |
