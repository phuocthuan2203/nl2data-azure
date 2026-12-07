# P4.1 — Kế hoạch phân rã và phụ thuộc triển khai

Trạng thái: đã chấp nhận · 07/12/2026 · Phạm vi: I1, Financial. Kế hoạch này không cho phép tự cấp phát tài nguyên hoặc mở tài sản evaluator. Một Work Package (WP) là đơn vị giao mặc định; Work Item là đơn vị kết quả có thể kiểm chứng. Milestone (MS) là cổng kết quả, không phải phase tuần tự. Coordinator giao lại phần còn dở theo trạng thái và bằng chứng trong chính kế hoạch này hoặc cơ chế trạng thái được quyết định ở P4 sau; P4.1 không xây cơ chế đó. Worker tự hoàn thành các item đã đủ điều kiện, kiểm thử và báo kết quả, commit/revision, item, bằng chứng, trở ngại và bước tiếp theo theo kênh được giao; không cần duyệt từng item. Mục tiêu kích thước phiên 30 phút–2 giờ, có thể tiếp tục lâu hơn, không phải ước lượng cam kết.

Nguồn thẩm quyền: [SRS](../docs/00-srs.md), [Evaluation](../docs/00-evaluation.md), [Technology Stack](../docs/00-tech-stack.md), [Project Design v1.0](../docs/00-project-design.md); [asset inventory](../docs/transition/asset-inventory.md), [knowledge audit](../docs/transition/financial-knowledge-audit.md), [implementation lessons](../docs/transition/implementation-lessons.md). Quyết định thiết kế giữ nguyên; đường dẫn module dưới đây là phân vùng sở hữu đề xuất, không phải interface Python đã chốt.

## 1. Baseline và đối chiếu

- Repository tại thời điểm kiểm tra ở `main`, HEAD `83d0ab0`, working tree sạch; chỉ có tài liệu, schema/snapshot metadata và canonical assets, chưa có ứng dụng. Trạng thái bàn giao phiên trước liệt kê ba file thay đổi nhưng Git hiện không xác nhận thay đổi đó. README còn mô tả P1; bối cảnh chuyển sang chuẩn bị triển khai lấy từ yêu cầu hiện hành và Project Design, không sửa README trong P4.1.
- Financial có 8 bảng, 55 cột, snapshot 1.079.680 dòng theo manifest; seed nằm trong image đã pin, không nằm trong repository. Canonical `i1-financial-v1` gồm 79 knowledge unit; dispositions chỉ là lineage, exclusions chỉ là giới hạn. Graph dự kiến 143 vertex và 415 edge; đây là kỳ vọng projection, chưa phải readback Azure. Bằng chứng K1 cuối do owner giữ chưa đối chiếu trực tiếp. Xem inventory để tái lập và kiểm chứng, không kế thừa code lịch sử.
- **FR-10 đã được đồng bộ:** FAILED bao gồm lỗi kỹ thuật và thất bại xử lý; `outcome_reason` phân biệt nguyên nhân, action ban đầu được giữ và terminal action null khi không có hành vi hợp lệ.
- Các điểm còn lại đã đối chiếu: `start/resume` chung; clarification interactive 3/evaluation 1 và Proposed correction 2 toàn Run, không reset khi resume; canonical/projection và SQL evidence tách kết quả được chuyển giao; snapshot/model/safety công bằng, evaluator độc lập; dev tin cậy không public, production Entra và owner kiểm tra tại backend; local kết nối Azure và Container Apps theo mốc. Không thấy xung đột vật chất khác trong các điểm này. TSD-07 đã được chấp nhận; phiên bản tương thích sẽ được kiểm chứng và pin khi thiết lập. Chi tiết và rubric thuộc các tài liệu nguồn.

Các quyết định WD-04–WD-07 đã được owner chấp nhận: tách readiness nghiên cứu khỏi production; WP-05 sở hữu response composer dùng chung; đánh giá dev Baseline có thể bắt đầu sớm; evaluator có session, context, storage và quyền thực sự cách ly. Có thể dùng lại tài khoản Codex nếu context và credentials riêng không lộ sang engineering.

## 2. Milestone và cổng kết quả

| ID | Kết quả quan sát được và cổng hoàn thành |
|---|---|
| MS-01 Runtime Foundation | WP-01.1, WP-02.1–02.2, WP-03.1–03.2 và WP-10.1: gọi LLM thật được phép, SQL Financial thật, typed result và trace/usage truy xuất được; FT-01–03, FT-05–06, FT-10 liên quan. Không dùng mock làm bằng chứng live. |
| MS-02 Baseline E2E | MS-01 và WP-01.2, 04.1–04.2, 05.1–05.2, 08.1–08.2, 10.2: Answer/Clarify/Refuse, retrieval nghiệp vụ thật và giao kết quả đầy đủ qua HTTP/UI; BT-01–08, FT-04. Một lát cắt real E2E sớm hơn cổng này được yêu cầu ở WP-10.1. |
| MS-03 Graph Retrieval | WP-04.1–04.2, 06.1–06.3, 10.3: projection, ingest/readback và seed/traversal/selection/context trên asset và dịch vụ thật; KT-01–07. Không phụ thuộc MS-02. |
| MS-04 Proposed E2E | MS-01, MS-03 và WP-07.1–07.3, 08.1–08.2, 10.3: Orchestrator/Board, ba agent, validate/correction/clarification và giao kết quả; PT-01–10. Lát cắt chưa có Validator không phải MS-04. |
| MS-05 Development Evaluation | MS-02, MS-04, WP-09.1–09.3: evaluator độc lập chạy dev cả hai engine, đủ năm metric và phân tích hỗ trợ; BT-09, PT-11, KT-08. |
| MS-06 Release Readiness | MS-05 và WP-09.4: research regression đạt, evaluator cách ly, điều kiện so sánh phù hợp, môi trường thực tế được ghi và cấu hình formal freeze sau dev. Production readiness theo WP-10.4 là mục tiêu giao hàng riêng, không chặn formal. |
| MS-07 Formal Evaluation | MS-06 và WP-09.5: evaluator độc lập thực hiện formal, evidence và kết quả được phép sẵn sàng phân tích. Không tuning bằng formal. |

## 3. Quy ước đồ thị và Work Items

Bảng dưới là danh sách cạnh **đầy đủ ở cấp item**: cột `Start` liệt kê item phải hoàn thành trước khi bắt đầu item; `Tích hợp` liệt kê item phải hoàn thành trước khi chấp nhận item với hệ thống thật. `—` không có phụ thuộc item; các điều kiện E bên ngoài ở mục 5 vẫn áp dụng cho kiểm chứng tương ứng. Cạnh phụ thuộc hướng từ ID được liệt kê tới item của hàng; hợp hai cột là DAG. Item có thể thực hiện bằng fixture/hợp đồng trước khi phụ thuộc tích hợp sẵn sàng, nhưng chỉ đánh dấu hoàn thành sau cả kiểm chứng đã nêu. Phân biệt test cục bộ, test hợp đồng, live và đánh giá độc lập trong bằng chứng. Mỗi dòng gồm phạm vi, điều kiện đạt và phương pháp xác minh; không chia các thao tác lập trình thường lệ thành item riêng.

### WP-00 — Project Scaffolding and Shared Contracts

**Mục tiêu:** nền tảng chạy và hợp đồng tối thiểu để phân công; AD-01–06, FD-01–04, FD-06–09. **Sở hữu:** scaffold gốc, manifest/lock, `app/contracts/`, cấu hình chung. **Ranh giới:** thống nhất ví dụ dữ liệu với mọi WP trước khi thay đổi. **Cổng:** tất cả MS. **Rủi ro:** hợp đồng quá sớm hoặc không bảo toàn typed data.

| ID | Start | Tích hợp | Phạm vi, acceptance và xác minh |
|---|---|---|---|
| WP-00.1 | — | — | Thiết lập Python 3.13/uv, package, lệnh chạy và kiểm tra tối thiểu; dependencies được pin, cấu hình không chứa secret. Chạy cài đặt sạch và smoke cục bộ. Không yêu cầu Azure. |
| WP-00.2 | WP-00.1 | — | Chốt hợp đồng chạy được tối thiểu: RunContext/EngineResult, profile, typed QueryResult, executor, LLM/embedding, evidence, retrieval, API và persistence theo mục 4; ví dụ serialize/deserialize giữ kiểu và nullable, start/resume cùng input. Test contract/round-trip, các WP tiêu thụ cùng phiên bản. |

### WP-01 — Application Foundation

**Mục tiêu:** lifecycle và persistence bền vững; AD-04–05, FD-01–05, FD-08–09. **Sở hữu:** `app/application/`, `app/persistence/`, migrations. **Ranh giới:** engine contract, SQL result và recorder từ WP-00; API qua WP-08. **Cổng:** MS-01/02/04/06. **Rủi ro:** atomic resume, gián đoạn và isolation.

| ID | Start | Tích hợp | Phạm vi, acceptance và xác minh |
|---|---|---|---|
| WP-01.1 | WP-00.2 | — | Application DB, năm nhóm bảng FD-09, profile snapshot và persistence evidence; bảo toàn Decimal/date/timestamp/NULL, duplicate/order khi có yêu cầu, nullable usage. Migration và round-trip trên PostgreSQL test, không trộn Financial/Application DB; backup trước mọi thay đổi schema/dữ liệu thực. |
| WP-01.2 | WP-00.2 | WP-01.1 | Run Manager lưu trước trả ID, queue hữu hạn, start/resume nguyên tử, 5 slot, Waiting nhả slot, restart theo FD-05, owner và action/reason riêng. Test clarification, concurrent/restart, lỗi và không chạy trùng; FT-01,04,06–08. |

### WP-02 — LLM Integration, Trace and Usage

**Mục tiêu:** gọi model/embedding và evidence có thể truy xuất; FD-07–08, AD-03, TSD-01/04/05. **Sở hữu:** `app/integrations/llm/`, `app/observability/`, `prompts/shared/`. **Ranh giới:** persistence WP-01; prompt engine thuộc WP tương ứng. **Cổng:** MS-01 và các MS sau. **Rủi ro:** provider/MAF compatibility, retry trùng usage, chi phí chưa biết.

| ID | Start | Tích hợp | Phạm vi, acceptance và xác minh |
|---|---|---|---|
| WP-02.1 | WP-00.2 | — | Adapter Azure OpenAI LLM/embedding, structured output, prompt version, timeout/retry hữu hạn, Azure Identity; ghi usage mỗi invocation kể cả retry, chưa biết không ghi 0. Contract test bằng fake và smoke live được phép E2/E5; FT-05. |
| WP-02.2 | WP-00.2 | WP-01.1, WP-02.1 | Recorder run/span/event bền vững và usage, liên kết đúng run, redaction, OTel không thay thế evidence; truy xuất theo Run ID, failure lưu evidence được báo rõ. Test nested span, lỗi, retry/không đếm trùng và live persistence; FT-06,10. |

### WP-03 — Financial Database and SQL Executor

**Mục tiêu:** snapshot đúng và SQL an toàn với typed result; FD-03/06, TSD-03, KD-01. **Sở hữu:** `app/integrations/sql/`, công cụ setup Financial riêng. **Ranh giới:** contract executor WP-00, role do owner cấp; không chạm migration Application DB. **Cổng:** MS-01/02/04. **Rủi ro:** egress, parser, kiểu PostgreSQL.

| ID | Start | Tích hợp | Phạm vi, acceptance và xác minh |
|---|---|---|---|
| WP-03.1 | WP-00.1 | — | Quy trình khôi phục Financial đã pin, kiểm manifest/schema/hash theo inventory; local PostgreSQL trước, Azure chỉ sau E1/E5. Thực hiện backup trước import/schema/data change, test kiểm chứng snapshot và tách role setup/runtime. |
| WP-03.2 | WP-00.2 | WP-03.1 | Executor target-bound, read-only role/transaction, parser và giới hạn độc lập; trạng thái SUCCESS, SAFETY_REJECTED, EXECUTION_ERROR, TIMEOUT, RESOURCE_LIMIT; không cắt âm thầm. Test SQL hợp lệ/bị cấm, lỗi/timeout, full typed rows trên snapshot thật; FT-02–03. |

### WP-04 — Canonical Knowledge and Hybrid Search

**Mục tiêu:** một projection công bằng và hybrid retrieval dùng chung; BD-01/02, KD-01/02/04, TSD-01/05. **Sở hữu:** `app/knowledge/documents/`, `app/integrations/search/`, công cụ index. **Ranh giới:** cùng K-ID/version/index với WP-06, không cho Baseline duyệt graph. **Cổng:** MS-02/03. **Rủi ro:** dependency có trong index nhưng không thực sự tới Planner.

| ID | Start | Tích hợp | Phạm vi, acceptance và xác minh |
|---|---|---|---|
| WP-04.1 | WP-00.1 | — | Kiểm hash canonical/catalog, dựng projection 79 K-ID giữ content, mapping, dependency, scope, quyền và provenance; exclusions không thành facts. Test kiểm đủ và đối chiếu projection từ asset; KT-01–02. |
| WP-04.2 | WP-00.2, WP-04.1 | WP-02.1 | Index và Azure AI Search hybrid/RRF, lọc target/version, trả rank/ID và tài liệu có dependency thực sự dùng được; cùng embedding/model/index hoặc chứng minh tương đương. Test fixture rồi ingest/query live E2/E3/E5; KT-02,04 và BT-03. |

### WP-05 — Baseline Engine

**Mục tiêu:** baseline trực tiếp không đồ thị, giao kết quả; BD-01–05, AD-03/04, FD-03–08. **Sở hữu:** `app/engines/baseline/`, `prompts/baseline/`, shared `app/response/`. **Ranh giới:** gọi shared executor/retrieval/LLM; không chỉnh Proposed hay shared contract. **Cổng:** MS-02/05. **Rủi ro:** đúng SQL nhưng không delivery, mất intent.

| ID | Start | Tích hợp | Phạm vi, acceptance và xác minh |
|---|---|---|---|
| WP-05.1 | WP-00.2 | WP-02.1, WP-03.2, WP-04.2 | Direct generation với full schema, câu hỏi/lịch sử, business context có budget 4.000 token, không correction/graph; Answer, Clarify, Refuse và lỗi tách biệt. Test synthetic contract, SQL valid chạy qua executor thật, BT-01–06. |
| WP-05.2 | WP-00.2, WP-05.1 | WP-01.2, WP-02.2 | Resume cùng run và triển khai shared response composer tại `app/response/`, tái sử dụng cho cả hai engine, giao đủ kết quả được phép, lưu final SQL/result/delivery/evidence; test qua API khi WP-08 sẵn sàng, FT-04, BT-04,07–08. |

### WP-06 — Knowledge Graph and Graph Retrieval

**Mục tiêu:** graph canonical thật và retrieval theo nhu cầu; KD-01–08, BD-02, TSD-05. **Sở hữu:** `app/knowledge/graph/`, `app/integrations/gremlin/`, công cụ projection/ingest. **Ranh giới:** dùng asset và search contract của WP-04; xuất retrieval evidence/context cho WP-07. **Cổng:** MS-03/04/05. **Rủi ro:** Gremlin partition/serialization, fan-out, prerequisite bị mất.

| ID | Start | Tích hợp | Phạm vi, acceptance và xác minh |
|---|---|---|---|
| WP-06.1 | WP-00.1, WP-04.1 | — | Dựng graph projection từ canonical/catalog: 4 vertex labels, 5 edge labels, dự kiến 143/415, đúng hướng FK, roles, scope/version. Test local từng label, endpoint, property và mapping, KT-01–02. |
| WP-06.2 | WP-00.2, WP-06.1 | — | Ingest idempotent trong target/version được cho phép, readback Cosmos Gremlin theo label, endpoint, property và constraint; kiểm partition/driver và báo mismatch, không chỉ đếm. Test local rồi live E4/E5; KT-03. |
| WP-06.3 | WP-00.2, WP-06.1 | WP-04.2, WP-06.2 | Seed theo từng nhu cầu, traversal giới hạn, selection/dependency closure, merge/history và active context; trace rank, đường đi, thiếu hụt, budget; giữ câu hỏi gốc, không so RRF xuyên query như cùng thang. Test K060–K012–K002, hai đường district, scope/fan-out/giới hạn, sau đó truy vấn graph/search thật; KT-04–07. |

### WP-07 — Proposed Engine

**Mục tiêu:** ba agent và deterministic Orchestrator với Board; PD-01–06, FD-02–08, KD-04–07. **Sở hữu:** `app/engines/proposed/`, `prompts/proposed/`. **Ranh giới:** dùng retrieval contract, executor, evidence và lifecycle chung; không sửa graph hoặc Baseline. **Cổng:** MS-04/05. **Rủi ro:** ngữ nghĩa không được validator phát hiện, quota/reset, gắn sai candidate.

| ID | Start | Tích hợp | Phạm vi, acceptance và xác minh |
|---|---|---|---|
| WP-07.1 | WP-00.2 | WP-02.1, WP-03.2 | Interpreter/Planner, Board và Orchestrator xác định tới SQL execution theo retrieval fixture, bảo toàn intent và liên kết candidate/result; test contract và một lát cắt real có retrieval tạm được gắn nhãn chưa validated, PT-01/03/04 một phần. |
| WP-07.2 | WP-00.2, WP-07.1 | WP-02.2 | Validator độc lập về prompt/lần suy luận sau thực thi, feedback từ executor/validator, correction tối đa 2 toàn Run, lịch sử candidate/verdict, exhausted FAILED; không nới an toàn, không chọn theo oracle. Test synthetic sai→sửa đúng, hết quota, lỗi hạ tầng và liên kết bằng chứng; PT-05–07/10. |
| WP-07.3 | WP-00.2, WP-07.1 | WP-01.2, WP-05.2, WP-06.3, WP-07.2 | Dùng shared response composer WP-05, không sao chép logic; nối graph thật, resume phân tích lại intent, tái dùng context phù hợp, không reset correction, validate candidate mới và giao kết quả được chọn; test E2E synthetic thật Answer/Clarify/Refuse, correction và trace; PT-01–10. |

### WP-08 — HTTP API and Web UI

**Mục tiêu:** tiếp nhận, poll, resume, giao đầy đủ kết quả và xem trace; AD-04–06, FD-01–03/08, TSD-02. **Sở hữu:** `app/api/`, `app/web/`, templates/static. **Ranh giới:** contract WP-00, Run Manager WP-01; auth production tích hợp WP-10. **Cổng:** MS-02/04/06. **Rủi ro:** preview bị nhầm với full result, lộ run người khác.

| ID | Start | Tích hợp | Phạm vi, acceptance và xác minh |
|---|---|---|---|
| WP-08.1 | WP-00.2 | WP-01.2 | HTTP start/poll/resume/result/evidence được cấp quyền, owner và lỗi rõ; API contract fixtures trước, sau đó test trạng thái, atomic reply, full typed result và quyền qua backend. |
| WP-08.2 | WP-00.2 | WP-02.2, WP-08.1 | Jinja2/HTMX/Bootstrap UI chọn engine, poll, clarification, response/table đủ dữ liệu, trace/usage/cost; test trình duyệt và API với dữ liệu synthetic, bao gồm failure và kết quả lớn, BT-07–08/PT-09–10. |

### WP-09 — Independent Evaluation

**Mục tiêu:** evaluator độc lập chạy HTTP và tính metric theo rubric; AD-06, ED-01–05, KD-08. **Sở hữu:** môi trường evaluator riêng do owner cấp, không đặt tài sản riêng vào repository engineering. **Ranh giới:** chỉ HTTP contract/evidence và kết quả chia sẻ đã được phép; truy cập thực tế phải được cô lập ở E6. **Cổng:** MS-05–07. **Rủi ro:** rò benchmark, rubric chưa chốt, judge/cost.

| ID | Start | Tích hợp | Phạm vi, acceptance và xác minh |
|---|---|---|---|
| WP-09.1 | — | — | Owner thiết lập E6; evaluator chuẩn bị runner/scorer bằng dữ liệu synthetic và HTTP contract công khai, không mở private assets trước isolation; kiểm quyền âm tính, không chia sẻ oracle/reply/trace riêng. Công cụ evaluator theo TSD-07 đã duyệt. |
| WP-09.2 | WP-09.1, WP-00.2 | WP-08.1 | Trong môi trường evaluator, hoàn thiện CLI do owner chạy tại terminal, không cần Codex chạy liên tục; chọn engine, split và profile, tự gọi HTTP, tự dùng frozen reply được phép chỉ khi clarification hợp lệ, không nhập đáp án thủ công. Hiển thị số ca hoàn tất/tổng, thời gian, trạng thái, lỗi và usage/cost có sẵn; lưu evidence từng ca bền vững, resume an toàn giữ điều kiện freeze, case/repetition, lịch sử attempt và mẫu số, không bỏ lỗi, chấm trùng hoặc báo cáo chọn lọc. Xuất báo cáo metric, artifact machine-readable và summary được phép. Test ngắt/resume và các yêu cầu CLI bằng synthetic; hoàn thiện scoring SSA/EX/QT Macro-F1/CSR/FAA; typed comparison, hành vi đầu, delivered, denominator cố định, FAIL/UNRESOLVED theo đặc tả. Synthetic contract test, kiểm QT technical failure/UNRESOLVED và rubric/Judge trước formal; không để runtime thấy ground truth. |
| WP-09.3 | WP-09.2, WP-10.2 | WP-10.3 | Evaluator chạy Baseline development 30 ca ngay sau MS-02 và interface evaluator sẵn sàng; hoàn thành tăng dần, không chờ Proposed. Hoàn tất item khi đã chạy cả hai engine trong isolation với điều kiện so sánh tương ứng; nếu engine hoặc điều kiện liên quan thay đổi, chạy lại phần bị ảnh hưởng khi cần. Evaluator báo đủ năm metric theo eligibility, lỗi, retrieval/correction, latency/token/cost và unknown; kỹ sư chỉ nhận aggregate/evidence được phép. Đối chiếu BT-09, PT-11, KT-08; lặp/tune chỉ dev. |
| WP-09.4 | WP-09.3 | — | Research regression bắt buộc đạt trên môi trường thực tế, hai engine hoàn chỉnh, evaluator cách ly và điều kiện so sánh phù hợp; ghi môi trường thực tế. Không yêu cầu production deployment. Đối chiếu FT/BT/PT/KT liên quan nghiên cứu; Xác minh benchmark/oracle, nguồn gốc với giảng viên, judge/rubric, QT edge cases, phiên bản code/data/knowledge/benchmark, model/profile/evaluator, repetitions/điều kiện dừng; freeze sau dev. Receipt không tiết lộ nội dung riêng. |
| WP-09.5 | WP-09.4 | — | Evaluator độc lập thực hiện formal ít nhất 120 × 2 run ban đầu, mục tiêu 3 lần nếu nguồn lực cho phép; báo mọi lần, evidence được phép và thống kê, không tuning hay chọn lần tốt nhất. Kiểm freeze và tính toàn vẹn trước/sau. |

### WP-10 — Integration and Azure Deployment

**Mục tiêu:** tích hợp tăng dần, E2E sớm, deployment readiness; AD-05/06, FD-01/05/08, TSD-04–06. **Sở hữu:** `app/main.py`, cấu hình deployment/container, integration tests; phối hợp lần lượt với chủ sở hữu manifest/migrations. **Ranh giới:** không tự cấp phát Azure, thay quyền hay đọc secrets; owner xử lý E1–E7. **Cổng:** MS-01–06. **Rủi ro:** network Container Apps–PostgreSQL và budget.

| ID | Start | Tích hợp | Phạm vi, acceptance và xác minh |
|---|---|---|---|
| WP-10.1 | WP-00.2 | WP-01.1, WP-02.2, WP-03.2 | Lát cắt sớm: câu hỏi synthetic qua đường tích hợp mỏng, gọi LLM thật, SQL thật trên snapshot, typed result và evidence truy xuất được; nếu retrieval/API chưa sẵn thì ghi rõ chưa đạt MS-02. Test live có chi phí được phép, FT-01–03/05–06/10. |
| WP-10.2 | WP-00.2 | WP-01.2, WP-05.2, WP-08.2 | Nối Baseline, Search, Run Manager, API/UI; chứng minh real E2E Answer/Clarify/Refuse, full delivery, trace và failure; BT-01–08, FT-04. Kiểm test contract trước rồi live E1–E3/E5. |
| WP-10.3 | WP-00.2 | WP-06.3, WP-07.3, WP-08.2 | Nối graph và Proposed vào cùng ứng dụng, kiểm equivalence/target/version, validation/correction và delivery thật; KT-03–07, PT-01–10. So với WP-10.2 cùng snapshot/profile/model/safety, không tuyên bố metric bằng smoke. |
| WP-10.4 | WP-00.2 | WP-10.2, WP-10.3 | Mục tiêu delivery production độc lập với formal: regression deployment, năm run đồng thời thật, restart, access isolation production, image và Azure Container Apps readiness; kiểm Entra/owner, managed identity, Key Vault, network tới PostgreSQL, observability và cost controls trên tài nguyên E7 được cấp. FT-07–09; lỗi hoặc fallback ghi rõ, không nhận deployment hoàn chỉnh nếu network/auth chưa chứng minh. |

## 4. Hợp đồng và ownership

WP-00.2 định nghĩa response contract tối thiểu, tách typed result đầy đủ, selected result và delivered response; WP-05 sở hữu `app/response/`, WP-07 tiêu thụ, WP-08 sở hữu HTTP/UI. WP-00.2 chỉ xác định dữ liệu tối thiểu và ví dụ có thể thực thi, không dựng framework mới: (1) `RunContext` bất biến với request gốc, owner/target, interactions, profile snapshot và state; `EngineResult` tách status/action/reason/response/result reference; `start/resume`; (2) `ExecutionProfile` có kiểu, quota/timeouts/version, không secret; (3) `QueryResult` có column metadata, rows, count, completeness và serialization giữ kiểu; SQL Executor ràng buộc target với outcome an toàn; (4) LLM/embedding input/output và prompt version, invocation usage/trace; (5) retrieval nhận question/history/target/version/needs, trả K-ID, content, rank, provenance, relationships, limits; (6) HTTP start/poll/resume/result/evidence với ownership; (7) persistence cho run/message/trace/result/usage, phân biệt final candidate với delivered result. Ví dụ fixture synthetic phải chỉ ra failure nullable và kết quả chưa đầy đủ. Thay đổi contract qua coordinator và các consumer, chạy contract tests trước tích hợp.

Trong mỗi wave, một worker sở hữu độc quyền từng phân vùng WP nêu trên. WP-00 giữ manifest, lock, cấu hình chung và contracts; WP-01 giữ mọi migration; WP-10 giữ entry point/deployment; WP-02 giữ prompts/shared; từng engine giữ prompt riêng. Worker khác đề xuất dependency hay route qua thay đổi nhỏ được bàn giao cho chủ file; không đồng thời sửa manifest, lock, entry point, migration hoặc shared config. Chủ file tích hợp tuần tự trên revision chung, khóa phiên bản, chạy smoke/contract; nếu cần đổi contract thì dừng các consumer bị ảnh hưởng, không dừng workstream độc lập. Tên thư mục có thể điều chỉnh một lần khi scaffold, giữ ownership nhất quán.

Biến thể có căn cứ: Baseline dùng document retrieval còn Proposed dùng graph retrieval; cả hai giữ target/version, provenance và budget contract, thay adapter/chiến lược, không thêm registry. WP-04.1/06.1 chứng minh projection tương đương; WP-10.2/10.3 kiểm consumer và tính công bằng.

## 5. Điều kiện bên ngoài và quyền

Các E là điều kiện bên ngoài, không phải Work Item; owner thao tác tài nguyên/permissions/cost, worker chỉ tích hợp ứng dụng và xác minh quyền đã được cho phép, không xuất secret. Chưa có bằng chứng các điều kiện đã sẵn sàng.

| ID | Owner chuẩn bị | Ảnh hưởng và xác minh |
|---|---|---|
| E1 | Kiểm kê tài nguyên và chi phí hiện có, chọn Resource Group, lập budget/cảnh báo trong giới hạn 100 USD, quyết định quyền chi và region. | Cần trước setup/chi phí Azure, không chặn scaffold/fake/local projection. Không mặc định tạo resource. |
| E2 | Azure OpenAI deployment GPT-4.1 mini và text-embedding-3-small ban đầu, quyền Entra và quota; cho phép chi phí kiểm thử cần thiết. | Chặn live WP-02.1, 04.2, 10.1 và evaluation; adapter/test fake bắt đầu được. Model/judge formal quyết sau dev. |
| E3 | Azure AI Search service, quyền Entra hoặc key qua Key Vault, index và embedding access. | Chặn live hybrid/index WP-04.2 và MS-02/03; projection/local contract vẫn chạy. |
| E4 | Cosmos DB Gremlin account/database/graph, secret đăng ký Key Vault, quyền/key và giới hạn chi. | Chặn live WP-06.2–06.3/MS-03; projection và retrieval fixture song song được. |
| E5 | PostgreSQL server và hai logical database, phân quyền setup/runtime Financial read-only và Application read/write; Key Vault cho secret cần thiết, Entra/Azure CLI identity, quyền tối thiểu và connectivity development; backup trước sửa dữ liệu/schema. | Chặn live Azure SQL/persistence và MS-01; local PostgreSQL và code/test độc lập vẫn chạy. Worker xác minh access hợp lệ và snapshot mà không in credential. |
| E6 | Owner thiết lập môi trường, identity/quyền và kênh riêng cho evaluator, kiểm negative access thực tế; cho phép evaluator truy cập benchmark/oracle riêng và API/evidence được cấp quyền. | Chặn truy cập private và WP-09.1 hoàn tất; synthetic preparation có thể bắt đầu mà không có private data. Session, execution context, storage được phép và quyền phải thực sự tách biệt; có thể dùng lại tài khoản Codex khi context và credentials riêng không lộ sang engineering. Chỉ khác thư mục hoặc prompt không đủ. |
| E7 | Khi tới deployment: identity production/managed identity, Entra auth, RBAC, Key Vault references, ACR/Container Apps và network tới PostgreSQL; đánh giá chi phí trước hạ tầng phụ. | Chặn production readiness WP-10.4, không chặn MS-06 research readiness hay formal trên local được phép. Xác minh owner isolation/backend và kết nối thật; không tự tạo NAT Gateway. |

## 6. Đồ thị và wave

Đồ thị WP là hình chiếu rút gọn để phân công; vòng phản hồi ở runtime không phải cạnh phụ thuộc implementation. Cạnh item đầy đủ ở mục 3 mới là thẩm quyền. Mũi tên chỉ prerequisite → consumer; WP-09.1 độc lập E6, các cạnh WP thể hiện tích hợp chứ không chặn mọi item của WP.

```mermaid
flowchart LR
  W00[WP-00 Contracts] --> W01[WP-01 Foundation]
  W00 --> W02[WP-02 LLM and trace]
  W00 --> W03[WP-03 SQL]
  W00 --> W04[WP-04 Knowledge and search]
  W00 --> W08[WP-08 API and UI]
  W00 --> W09[WP-09 Evaluation]
  W04 --> W06[WP-06 Graph]
  W02 --> W05[WP-05 Baseline]
  W03 --> W05
  W04 --> W05
  W02 --> W07[WP-07 Proposed]
  W03 --> W07
  W06 --> W07
  W01 --> W10[WP-10 Integration]
  W05 --> W10
  W07 --> W10
  W08 --> W10
  W05 --> W07
  W10 -->|E2E checkpoints| W09
```

```mermaid
flowchart LR
  A[Wave 0: scaffold and contracts] --> B[Wave 1: foundation, SQL, LLM, knowledge]
  B --> C[Wave 2: Baseline, graph, API, Proposed slice]
  C --> D[Wave 3: integration and Proposed validation]
  C --> Y[Baseline dev evaluation]
  Y --> E[Wave 4: matched dev and research readiness]
  D --> E
  E --> F[Formal evaluation]
  X[Evaluator isolation and synthetic preparation] --> E
  A --> X
```

| Wave | Điều kiện vào và phân công song song | Checkpoint, kết quả, điều kiện ra |
|---|---|---|
| 0 | Một worker WP-00.1–00.2; owner khởi động E1/E6 độc lập. | Scaffold sạch, contract fixtures và phân vùng file được các consumer dùng. Không cần tài nguyên Azure. |
| 1 | Sau WP-00.2: tối đa 4 worker WP-01, WP-02, WP-03, WP-04; evaluator WP-09.1 có thể dùng slot thứ năm nếu E6/ủy quyền phù hợp, hoặc thay phiên khi quota hạn chế. WP-04.1 và WP-03.1 bắt đầu sau 00.1. | Contract tests, local PostgreSQL/projection; E1/E2/E5 cho WP-10.1 live sớm. Chưa chờ graph, UI hay foundation hoàn chỉnh. |
| 2 | Khi contract ổn: các worker chọn WP-05, WP-06, WP-08, WP-07.1 và evaluator theo readiness, tối đa 5 tổng; không cố định account. WP-06.1 sau 04.1, UI/agents dùng fixtures. | WP-10.1 chạy live sớm nhất khi phụ thuộc đủ; kiểm data flow tới delivery, WP-06 projection, test API contract. Các item live chờ E tương ứng, không chặn code độc lập. |
| 3 | Khi adapter sẵn: lần lượt WP-10.2 Baseline thật và WP-10.3 Proposed/graph thật, song song WP-07.2–07.3, evaluator WP-09.2 và phần graph/UI còn lại theo ownership. | MS-02/MS-03/MS-04 riêng khi từng cổng đạt; integration worker độc quyền entry point. Lát cắt Proposed chưa có Validator được gắn nhãn chưa hoàn chỉnh. |
| 4 | Evaluator bắt đầu WP-09.3 cho Baseline ngay sau WP-10.2 và WP-09.2; Proposed được đánh giá khi WP-10.3 sẵn sàng. WP-10.4 kiểm production độc lập trên E7; sau dev cả hai, WP-09.4 kiểm research regression và freeze. | MS-05 rồi MS-06 research readiness; formal WP-09.5 sau freeze, chỉ evaluator được phép. Production readiness theo dõi riêng. |

Tối đa thực tế là **5 worker đồng thời**, gồm evaluator nếu đã cách ly và có account/quyền riêng; ít hơn khi chỉ một số item đủ điều kiện, file chung hoặc Azure chưa sẵn. Worker mặc định GPT-6.1 Terra, effort low cho việc xác định, medium cho triển khai thường; tăng khi có lý do. Trước long-horizon goal session, xác minh CLI và quyền thực tế, không giả định capability.

```mermaid
flowchart LR
  R[MS-01 Runtime] --> B[MS-02 Baseline E2E]
  G[MS-03 Graph] --> P[MS-04 Proposed E2E]
  R --> P
  B --> D[MS-05 Dev evaluation]
  P --> D
  D --> F[MS-06 Readiness and freeze]
  F --> Z[MS-07 Formal]
```

## 7. Kiểm chứng, đường găng và rủi ro

- Danh mục kiểm chứng được giữ nguyên: FT-01, FT-02, FT-03, FT-04, FT-05, FT-06, FT-07, FT-08, FT-09, FT-10; BT-01, BT-02, BT-03, BT-04, BT-05, BT-06, BT-07, BT-08, BT-09; PT-01, PT-02, PT-03, PT-04, PT-05, PT-06, PT-07, PT-08, PT-09, PT-10, PT-11; KT-01, KT-02, KT-03, KT-04, KT-05, KT-06, KT-07, KT-08.
- Cổng FT: WP-01.1/01.2 và 10.1 kiểm FT-01–04,06; WP-02.1 kiểm FT-05; WP-10.4 kiểm FT-07–09 trên môi trường phù hợp; WP-02.2 và 10.1 kiểm FT-10. FT-09 chỉ được coi đạt với production auth, không suy từ dev không đăng nhập.
- Cổng BT: WP-05.1/05.2 và WP-10.2 kiểm BT-01–08, bao gồm business knowledge thật và giao đủ kết quả; WP-09.3 kiểm BT-09. Cổng PT: WP-07.1–07.3 và WP-10.3 kiểm PT-01–10; WP-09.3 kiểm PT-11. Cổng KT: WP-04.1/06.1 kiểm KT-01–02, WP-06.2 kiểm KT-03, WP-06.3/10.3 kiểm KT-04–07, WP-09.3 kiểm KT-08. Các acceptance gốc, không phải tên ID, quyết định đạt/chưa đạt.
- Trước mọi test live: owner xác nhận tài nguyên, quyền, chi phí và tài khoản được phép; báo tên cấu hình/version, kết quả, điều kiện môi trường, run ID và evidence đã làm sạch, không đưa private evaluation vào báo cáo. Mock chỉ chứng minh contract. Smoke đầu có thể dùng câu hỏi tổng hợp và lát cắt mỏng; MS-02 yêu cầu retrieval và cả API/UI thật. Không đặt accuracy target ngoài đặc tả.
- **Ứng viên đường găng, chưa phải đường găng tính theo thời gian:** (a) 00.1 → 00.2 → 01.1/02.1/03.1–03.2 → 02.2 → 10.1 → 05.1–05.2/08.1–08.2 → 10.2; (b) 04.1 → 06.1–06.2 → 06.3 cùng 04.2 → 07.3 cùng 07.1–07.2 → 10.3; (c) cả 10.2 và 10.3 cùng evaluator 09.1–09.2 → 09.3 → 09.4 → 09.5; WP-10.4 là nhánh production độc lập. Các nhánh hội tụ có phụ thuộc bổ sung trong bảng item; không suy ra ước lượng thời gian từ thứ tự này.
- **Rủi ro/điểm mở cần xử lý đúng thời điểm:** budget/quota/rights và E1–E7 chưa kiểm chứng; connectivity Azure PostgreSQL và MAF/Gremlin cần smoke thực tế; K1 receipt cuối và quyền phân phối codebook chỉ đối chiếu khi cần evidence/phân phối; judge model, chi tiết rubric/QT edge cases, repetitions và nguồn gốc benchmark với giảng viên phải chốt trước formal. Không có quyết định nào trong số này cho phép mở private assets cho engineering hoặc chặn các nhánh không phụ thuộc.
