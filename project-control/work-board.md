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

Ready cho phép bắt đầu phần độc lập, không khẳng định live integration đã sẵn sàng. Chưa xác minh E1–E7; evaluator chỉ được dùng tài sản riêng sau E6. Wave 1 đã tích hợp vào `develop`; Verified ghi nhận kiểm thử local, chưa thay thế acceptance tích hợp hoặc live.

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
| WP-05.1 | Verified | W2-INTEGRATION-BASELINE | develop | Baseline tích hợp; HTTP schema-only dùng model thật và Financial snapshot local. | Cần hybrid retrieval thật và acceptance đầy đủ. |
| WP-05.2 | Verified | W2-INTEGRATION-BASELINE | develop | Composer và Run Manager giao result cùng transaction; test PostgreSQL local. | Cần kiểm chứng live đầy đủ. |
| WP-06.1 | Verified | W4-INTEGRATION | develop | Merge `76ff65f`; projection graph và document cùng canonical release, test local. | Acceptance equivalence và graph thực theo kế hoạch. |
| WP-06.2 | Verified | WP-10-LIVE-WIRING | develop | Driver `gremlinpython==3.8.2` cài Python 3.13; GraphSON V2 và transport fixture được kiểm. | T2 báo chưa có graph live, data-plane credential, readback hoặc traversal; cần owner xử lý quyền/cấp graph theo phạm vi được phép. |
| WP-06.3 | Verified | W4-INTEGRATION | develop | Search fixture, graph transport xác định, dependency closure và evidence qua HTTP/PostgreSQL. | Chưa kiểm Search/graph live, KT-03–07. |
| WP-07.1 | Verified | W4-INTEGRATION | develop | Merge `cd7fc51`; MAF, Proposed và graph fixture nối runtime. | Cần kiểm chứng live đầy đủ. |
| WP-07.2 | Verified | W4-INTEGRATION | develop | Validator độc lập, correction và evidence qua HTTP/PostgreSQL fixture. | Cần nghiệm thu trong runtime live. |
| WP-07.3 | Verified | W4-INTEGRATION | develop | Shared composer/manager, clarification/resume, quota, typed delivery và graph fixture được kiểm local. | Chưa kiểm graph/Search live hoặc MS-04. |
| WP-08.1 | Verified | WP-10-LIVE-WIRING | develop | Evidence API thêm selected SQL/candidate/result, delivered link, profile và lọc trường công khai; test owner và PostgreSQL. | Cần xác thực production và acceptance đầy đủ. |
| WP-08.2 | Verified | WP-10-LIVE-WIRING | develop | UI hiển thị SQL, knowledge, validation/correction, usage và lỗi; test HTTP synthetic. | Cần owner thử UI với cả hai dịch vụ live và phân quyền production. |
| WP-09.1 | Ready | — | — | — | Chỉ chuẩn bị synthetic; E6 và kiểm tra cách ly bắt buộc trước tài sản riêng và hoàn tất. |
| WP-09.2 | Pending | — | — | — | Chờ Start: WP-09.1, WP-00.2; tích hợp: WP-08.1. Kiểm chứng E/live theo kế hoạch. |
| WP-09.3 | Pending | — | — | — | Chờ Start: WP-09.2, WP-10.2; tích hợp: WP-10.3. Kiểm chứng E/live theo kế hoạch. |
| WP-09.4 | Pending | — | — | — | Chờ Start: WP-09.3; tích hợp: —. Kiểm chứng E/live theo kế hoạch. |
| WP-09.5 | Pending | — | — | — | Chờ Start: WP-09.4; tích hợp: —. Kiểm chứng E/live theo kế hoạch. |
| WP-10.1 | In Progress | W2-INTEGRATION-BASELINE | develop | HTTP schema-only: Azure OpenAI, SQL trên snapshot local, evidence PostgreSQL; một chat request. | Chưa có PostgreSQL Azure và acceptance live đầy đủ. |
| WP-10.2 | In Progress | WP-10-LIVE-WIRING | develop | T1 báo smoke Baseline hybrid HTTP thành công trên branch `c4ea973`; Search ingestion đã merge. | T1 ghi một run synthetic `ValidationError` chưa rõ nguyên nhân; evidence mới chưa được kiểm live lại. Không merge commit T1 sau revision được giao. |
| WP-10.3 | In Progress | WP-10-LIVE-WIRING | develop | `owner-live` nối Cosmos client factory, Search hybrid và cả hai engine; HTTP/PostgreSQL với transport fixture. Regression 112 đạt, 2 smoke Azure opt-in skip; Ruff đạt. | T2 chưa có graph/credential và readback, traversal, Search seed live; cần factory được xác minh và acceptance PT/KT. Fixture không chứng minh Azure. |
| WP-10.4 | Ready | — | — | — | Start: WP-00.2 đã hoàn tất; tích hợp: WP-10.2, WP-10.3. Kiểm chứng E/live theo kế hoạch. |
