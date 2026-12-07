# Danh mục tài sản P1

Danh mục này ghi nhận đường dẫn dựa trên việc kiểm tra nguồn có thể truy cập vào ngày 07/12/2026. Các repository lịch sử chỉ dùng để tham khảo; không sao chép tệp runtime nào vào đây. “Đã xác minh” nghĩa là đã kiểm tra metadata/tài liệu, không đồng nghĩa với tái lập độc lập trừ khi được nêu rõ.

## Nghiên cứu và quyết định

| Tài sản | Nguồn đã kiểm tra | Phiên bản | Mục đích và trạng thái | Phân loại / điều chỉnh | Hạn chế và khoảng trống |
|---|---|---|---|---|---|
| Previous SRS | `/home/thuannp6/development/nl2sql-unified/docs/requirements/00-srs.md` | Hiện tại file; exact revision not established | Starting requirements source; historical | THAM KHẢO; refine for I1/Azure | Must compare against current owner decisions in P2 |
| Proposed design | `/home/thuannp6/development/nl2sql-unified/docs/requirements/proposed.md` | Hiện tại file | Prior graph/proposed-engine design; historical | THAM KHẢO; redesign for Azure | Implementation choices are obsolete unless revalidated |
| Previous delivery plan | `/home/thuannp6/development/nl2sql-unified/MIGRATION-PLAN.md` | Hiện tại file | Lịch sử delivery/migration plan | THAM KHẢO only | Do not resume old tasks or inherit grants |
| Research decisions | `/home/thuannp6/development/nl2sql-unified/data/financial/analysis/` | Reports include P3/P4 evidence | Schema, benchmark quality, leakage, SQL policy, compatibility | THAM KHẢO; individually validate in P2 | Lịch sử engineering decisions are not current requirements |
| Hiện tại metric decisions | Owner instruction in this session | 2026-12-07 | SSA means SQL Semantic Accuracy; FAA means Faithful/Final Answer Accuracy (delivered, grounded, correct, complete) | TÁI SỬ DỤNG as decisions; define predicates in P2 | Do not retroactively reinterpret historical scores |

## Cơ sở dữ liệu Financial

| Tài sản | Nguồn đã kiểm tra | Phiên bản | Mục đích và trạng thái | Phân loại / điều chỉnh | Hạn chế và khoảng trống |
|---|---|---|---|---|---|
| Dataset inventory | `/home/thuannp6/development/nl2sql-unified/data/financial/dataset/dataset-inventory.json` and `.md` | File metadata | Dataset contents and expected counts | THAM KHẢO; verify digest against available snapshot | Contents were not fully independently recomputed |
| Provenance/source files | `/home/thuannp6/development/nl2sql-unified/data/financial/dataset/sources/sources.json`, `database-image.json`, `pkdd99-financial-data-guide.txt` | Source metadata | Source provenance and licensing record | THAM KHẢO; carry forward verified attribution | Confirm redistribution terms before reuse |
| Schema snapshots | `/home/thuannp6/development/nl2sql-unified/data/financial/schema/schema-snapshot.json`, `physical-schema.json`, `schema-summary.md` | Snapshot metadata | Relational schema manifest | TÁI SỬ DỤNG after hash/count validation | Lịch sử expected 8 tables, 55 columns, 8 FKs; 1,079,680 rows; SHA-256 `515d2a3d647a88057a47f1bb4600aae42a56cb89b8aad24e44204ec33d5f9308`; current bytes not verified here |
| Build/verification scripts | `/home/thuannp6/development/nl2sql-unified/data/financial/scripts/` | Hiện tại source files | Inventory and physical schema construction | THAM KHẢO; inspect/rewrite as needed | Không khôi phục hoặc chuyển đổi dữ liệu |
| Data and dump/import assets | `/home/thuannp6/development/nl2sql-unified/data/financial/` | Exact dump/import source not established | Dataset delivery | CHƯA XÁC ĐỊNH; no copy | Need identify exact distributable PostgreSQL dump, DDL and init/conversion inputs, then hash-verify |
| Verification reports | `/home/thuannp6/development/nl2sql-unified/data/financial/analysis/physical-schema-verification.md`, `p3-verification.md`, `p4-verification.md` | Lịch sử reports | Counts and snapshot evidence | THAM KHẢO | Reconcile report claims to actual source artifact during P2 |

## Tri thức nghiệp vụ và đồ thị Financial

| Tài sản | Nguồn đã kiểm tra | Phiên bản | Mục đích và trạng thái | Phân loại / điều chỉnh | Hạn chế và khoảng trống |
|---|---|---|---|---|---|
| Canonical release | `/home/thuannp6/development/nl2sql-unified/data/financial/knowledge/canonical/i1-financial-v1/` | `i1-financial-v1` | Approved semantic knowledge release | TÁI SỬ DỤNG storage-neutral records; no bulk copy in P1 | User-specified expected 79 approved units (76 query-enabling, 3 context-only); confirm exact release manifest/digest against files |
| Release manifest | Same canonical directory, `manifest.json` if present | Chưa xác định until verified | Release digest and counts | THAM KHẢO | Chưa xác minh chính xác digest/số lượng |
| Knowledge audit and decisions | `/home/thuannp6/development/nl2sql-unified/data/financial/knowledge/canonical/i1-financial-v1/dispositions.jsonl`, `exclusions.jsonl`; `data/financial/knowledge/` | Release-bound | Accepted dispositions and excluded proposals | THAM KHẢO; distinguish accepted 79 from earlier 81-record K1 proposal | Do not use question-specific benchmark hints as runtime knowledge |
| Neutral domain/schema references | `/home/thuannp6/development/nl2sql-evaluation/shared/sources/financial-domain-reference.md`, `financial-schema.md`; source physical schema | Shared evaluation sources | Domain semantics and schema grounding | THAM KHẢO | Evaluation repo restricted; only shareable source documentation considered |
| Financial graph schema/projection | `/home/thuannp6/development/nl2sql-unified/data/financial/runtime/proposed/` and `docs/recovery/graph-recovery.md` | Lịch sử projection | Knowledge and schema graph metadata | THAM KHẢO for redesign only | Exact vertex/edge properties, stable IDs, dependency/join closure and loader verification must be extracted and verified; do not substitute ETF demo graph |
| Graph compatibility analysis | `/home/thuannp6/development/nl2sql-unified/data/financial/analysis/graph-schema-compatibility.md` | Lịch sử | Graph to relational relationship evidence | THAM KHẢO | Cosmos Gremlin mapping remains a P2 design task |

## Tài sản đánh giá và quyền quản lý

| Tài sản | Nguồn đã kiểm tra | Phiên bản | Mục đích và trạng thái | Phân loại / điều chỉnh | Hạn chế và khoảng trống |
|---|---|---|---|---|---|
| Accepted evaluation reference | `/home/thuannp6/development/nl2sql-evaluation` | Tag `p3-complete`, commit `9572c65f1327be9082ce22a309d682dc41991401` (owner-provided reference) | Evaluator-controlled accepted benchmark | THAM KHẢO only | Formal cases, SQL, results, frozen replies and traces are evaluator-only; not inspected/copied/executed |
| Shareable methodology | `/home/thuannp6/development/nl2sql-evaluation/shared/methodology/I1-benchmark-design-and-methodology.md` and `docs/p4-development-release.md` | Lịch sử | Method and acceptance context | THAM KHẢO | Repository permissions are restricted; detailed predicates require evaluator confirmation |
| Shareable source manifests | `/home/thuannp6/development/nl2sql-evaluation/shared/sources/` (dataset inventory, schema snapshot, provenance, canonical knowledge manifest) | Lịch sử | Non-case source metadata | THAM KHẢO | No formal/private directories read |
| Expected benchmark inventory | Owner-provided P1 context | 120 formal; 30 development; 120 typed oracles across both sets | Inventory expectation, not independently verified | Preserve evaluator custody | Evaluator to verify counts and provide signed/shareable manifest evidence |
| Metric contract D01-D05 | Exact authoritative contract not identified | Chưa xác định | Metrics and scoring rules | Chưa giải quyết | Owner confirmed SSA and FAA names only; exact predicates, eligibility/denominators, typed comparison, unresolved case and historical clarification rules require evaluator-supplied contract. No metric rules invented. |

## Bằng chứng công nghệ Azure

| Tài sản | Nguồn đã kiểm tra | Phiên bản | Mục đích và trạng thái | Phân loại / điều chỉnh | Khoảng trống |
|---|---|---|---|---|---|
| Azure assessment | `/home/thuannp6/development/azure-experiment/AZURE-MIGRATION-ASSESSMENT.md` | Hiện tại assessment | Verified technology/integration findings and limitations | THAM KHẢO; preferred stack, revalidate current versions in P2 | Assessment evidence is historical, no resources changed |
| Experiment guide | `/home/thuannp6/development/azure-experiment/README.md` | Hiện tại | Reproduction notes for experiments | THAM KHẢO | Không gọi inference hoặc cấp phát tài nguyên |
| Dependency metadata | `/home/thuannp6/development/azure-experiment/pyproject.toml` | Python `>=3.13,<3.14`; Agent Framework `>=1.18.0`; Gremlin `3.8.2`; other dependencies ranged | Python 3.13, FastAPI, Agent Framework, Azure identity/search, OpenAI, Gremlin, psycopg | THAM KHẢO; resolve exact lock versions in design | Not a production lockfile |
| Integration experiments | `app.py`, `azure_runtime.py`, `multi_agent.py`, `rag_demo.py`, `graph_rag_demo.py`, `postgres_demo.py` in Azure experiment repo | Lịch sử | Working examples for preferred Azure OpenAI/Embeddings, AI Search, Cosmos Gremlin, PostgreSQL, Entra/Managed Identity, Container Apps/ACR | THAM KHẢO only; independently design implementation | Vấn đề egress của PostgreSQL trên cloud vẫn chưa được giải quyết; khả năng phát triển cục bộ là vấn đề riêng và chưa bị bác bỏ |

## Phối hợp agent và cô lập

| Tài sản/năng lực | Nguồn đã kiểm tra | Trạng thái | Phân loại / điều chỉnh | Khoảng trống/hạn chế |
|---|---|---|---|---|
| Codex CLI and agent tooling | Hiện tại session runtime exposes Codex tools and collaboration APIs | Khả dụng trong phiên này | TÁI SỬ DỤNG when useful | Cross-session autonomous coordination is not established |
| AgentKit skills | `/home/thuannp6/.agents/skills/` | Installed skill catalog includes scout, plan, cook, research, test, code review, worktree, context engineering | THAM KHẢO and select relevant skill per task | Skill availability does not grant access or authority |
| Lịch sử profile metadata | `/home/thuannp6/development/nl2sql-unified/.codex/config.toml`, `.codex/agents/*.toml` | Present, not reproduced | THAM KHẢO only for capability lessons | Do not copy profiles/credentials/authentication/permissions or T0-T6 roster; inspect non-secret metadata only as needed |
| Hooks and shared-state behavior | Lịch sử repository AgentKit metadata/configuration | Not fully verified | THAM KHẢO | Hook behavior and worktree/shared-state limitations remain to be documented from safe metadata |
| Evaluator isolation | No isolated evaluator execution boundary established in this workspace | Chưa có/chưa xác minh | Must keep engineering work to shareable metadata | No self-granted evaluator access; request independent evaluator for restricted checks |

## Bằng chứng còn thiếu trước P2

1. Confirm exact SRS/design/plan revisions and current ownership.
2. Hash-check canonical `i1-financial-v1` manifest and count/category totals; identify final reviewed semantic decisions and schema dependencies.
3. Locate exact source dataset, PostgreSQL dump, DDL, init/conversion scripts, and licensing evidence.
4. Verify full Financial graph labels/properties/edge semantics, IDs, transforms, loader/verification manifests and retrieval/join closure from sanitized sources.
5. Obtain an evaluator-approved shareable D01-D05 contract and benchmark count/acceptance manifest; retain custody of raw cases.
6. Confirm current collaboration tools, profile aliases, hook behavior and whether any evaluator-isolated execution environment exists.
7. Record PostgreSQL cloud egress finding separately from local setup feasibility.
