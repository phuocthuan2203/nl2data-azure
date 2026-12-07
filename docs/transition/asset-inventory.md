# P1 asset inventory

Inventory is path-level and based on source inspection available on 2026-12-07. Historical repositories are references only; none of their runtime files are copied here. “Verified” means inspected metadata/documentation, not independent reproduction unless stated.

## Research and decisions

| Asset | Verified source | Version | Purpose and status | Classification / adaptation | Restriction and gap |
|---|---|---|---|---|---|
| Previous SRS | `/home/thuannp6/development/nl2sql-unified/docs/requirements/00-srs.md` | Current file; exact revision not established | Starting requirements source; historical | REFERENCE; refine for I1/Azure | Must compare against current owner decisions in P2 |
| Proposed design | `/home/thuannp6/development/nl2sql-unified/docs/requirements/proposed.md` | Current file | Prior graph/proposed-engine design; historical | REFERENCE; redesign for Azure | Implementation choices are obsolete unless revalidated |
| Previous delivery plan | `/home/thuannp6/development/nl2sql-unified/MIGRATION-PLAN.md` | Current file | Historical delivery/migration plan | REFERENCE only | Do not resume old tasks or inherit grants |
| Research decisions | `/home/thuannp6/development/nl2sql-unified/data/financial/analysis/` | Reports include P3/P4 evidence | Schema, benchmark quality, leakage, SQL policy, compatibility | REFERENCE; individually validate in P2 | Historical engineering decisions are not current requirements |
| Current metric decisions | Owner instruction in this session | 2026-12-07 | SSA means SQL Semantic Accuracy; FAA means Faithful/Final Answer Accuracy (delivered, grounded, correct, complete) | REUSE as decisions; define predicates in P2 | Do not retroactively reinterpret historical scores |

## Financial database

| Asset | Verified source | Version | Purpose and status | Classification / adaptation | Restriction and gap |
|---|---|---|---|---|---|
| Dataset inventory | `/home/thuannp6/development/nl2sql-unified/data/financial/dataset/dataset-inventory.json` and `.md` | File metadata | Dataset contents and expected counts | REFERENCE; verify digest against available snapshot | Contents were not fully independently recomputed |
| Provenance/source files | `/home/thuannp6/development/nl2sql-unified/data/financial/dataset/sources/sources.json`, `database-image.json`, `pkdd99-financial-data-guide.txt` | Source metadata | Source provenance and licensing record | REFERENCE; carry forward verified attribution | Confirm redistribution terms before reuse |
| Schema snapshots | `/home/thuannp6/development/nl2sql-unified/data/financial/schema/schema-snapshot.json`, `physical-schema.json`, `schema-summary.md` | Snapshot metadata | Relational schema manifest | REUSE after hash/count validation | Historical expected 8 tables, 55 columns, 8 FKs; 1,079,680 rows; SHA-256 `515d2a3d647a88057a47f1bb4600aae42a56cb89b8aad24e44204ec33d5f9308`; current bytes not verified here |
| Build/verification scripts | `/home/thuannp6/development/nl2sql-unified/data/financial/scripts/` | Current source files | Inventory and physical schema construction | REFERENCE; inspect/rewrite as needed | No restore or migration performed |
| Data and dump/import assets | `/home/thuannp6/development/nl2sql-unified/data/financial/` | Exact dump/import source not established | Dataset delivery | UNKNOWN; no copy | Need identify exact distributable PostgreSQL dump, DDL and init/conversion inputs, then hash-verify |
| Verification reports | `/home/thuannp6/development/nl2sql-unified/data/financial/analysis/physical-schema-verification.md`, `p3-verification.md`, `p4-verification.md` | Historical reports | Counts and snapshot evidence | REFERENCE | Reconcile report claims to actual source artifact during P2 |

## Financial business knowledge and graph

| Asset | Verified source | Version | Purpose and status | Classification / adaptation | Restriction and gap |
|---|---|---|---|---|---|
| Canonical release | `/home/thuannp6/development/nl2sql-unified/data/financial/knowledge/canonical/i1-financial-v1/` | `i1-financial-v1` | Approved semantic knowledge release | REUSE storage-neutral records; no bulk copy in P1 | User-specified expected 79 approved units (76 query-enabling, 3 context-only); confirm exact release manifest/digest against files |
| Release manifest | Same canonical directory, `manifest.json` if present | Unknown until verified | Release digest and counts | REFERENCE | Exact digest/count validation remains open |
| Knowledge audit and decisions | `/home/thuannp6/development/nl2sql-unified/data/financial/knowledge/canonical/i1-financial-v1/dispositions.jsonl`, `exclusions.jsonl`; `data/financial/knowledge/` | Release-bound | Accepted dispositions and excluded proposals | REFERENCE; distinguish accepted 79 from earlier 81-record K1 proposal | Do not use question-specific benchmark hints as runtime knowledge |
| Neutral domain/schema references | `/home/thuannp6/development/nl2sql-evaluation/shared/sources/financial-domain-reference.md`, `financial-schema.md`; source physical schema | Shared evaluation sources | Domain semantics and schema grounding | REFERENCE | Evaluation repo restricted; only shareable source documentation considered |
| Financial graph schema/projection | `/home/thuannp6/development/nl2sql-unified/data/financial/runtime/proposed/` and `docs/recovery/graph-recovery.md` | Historical projection | Knowledge and schema graph metadata | REFERENCE for redesign only | Exact vertex/edge properties, stable IDs, dependency/join closure and loader verification must be extracted and verified; do not substitute ETF demo graph |
| Graph compatibility analysis | `/home/thuannp6/development/nl2sql-unified/data/financial/analysis/graph-schema-compatibility.md` | Historical | Graph to relational relationship evidence | REFERENCE | Cosmos Gremlin mapping remains a P2 design task |

## Evaluation assets and custody

| Asset | Verified source | Version | Purpose and status | Classification / adaptation | Restriction and gap |
|---|---|---|---|---|---|
| Accepted evaluation reference | `/home/thuannp6/development/nl2sql-evaluation` | Tag `p3-complete`, commit `9572c65f1327be9082ce22a309d682dc41991401` (owner-provided reference) | Evaluator-controlled accepted benchmark | REFERENCE only | Formal cases, SQL, results, frozen replies and traces are evaluator-only; not inspected/copied/executed |
| Shareable methodology | `/home/thuannp6/development/nl2sql-evaluation/shared/methodology/I1-benchmark-design-and-methodology.md` and `docs/p4-development-release.md` | Historical | Method and acceptance context | REFERENCE | Repository permissions are restricted; detailed predicates require evaluator confirmation |
| Shareable source manifests | `/home/thuannp6/development/nl2sql-evaluation/shared/sources/` (dataset inventory, schema snapshot, provenance, canonical knowledge manifest) | Historical | Non-case source metadata | REFERENCE | No formal/private directories read |
| Expected benchmark inventory | Owner-provided P1 context | 120 formal; 30 development; 120 typed oracles across both sets | Inventory expectation, not independently verified | Preserve evaluator custody | Evaluator to verify counts and provide signed/shareable manifest evidence |
| Metric contract D01-D05 | Exact authoritative contract not identified | Unknown | Metrics and scoring rules | Unresolved | Owner confirmed SSA and FAA names only; exact predicates, eligibility/denominators, typed comparison, unresolved case and historical clarification rules require evaluator-supplied contract. No metric rules invented. |

## Azure technology evidence

| Asset | Verified source | Version | Purpose and status | Classification / adaptation | Gap |
|---|---|---|---|---|---|
| Azure assessment | `/home/thuannp6/development/azure-experiment/AZURE-MIGRATION-ASSESSMENT.md` | Current assessment | Verified technology/integration findings and limitations | REFERENCE; preferred stack, revalidate current versions in P2 | Assessment evidence is historical, no resources changed |
| Experiment guide | `/home/thuannp6/development/azure-experiment/README.md` | Current | Reproduction notes for experiments | REFERENCE | No inference or provisioning performed |
| Dependency metadata | `/home/thuannp6/development/azure-experiment/pyproject.toml` | Python `>=3.13,<3.14`; Agent Framework `>=1.18.0`; Gremlin `3.8.2`; other dependencies ranged | Python 3.13, FastAPI, Agent Framework, Azure identity/search, OpenAI, Gremlin, psycopg | REFERENCE; resolve exact lock versions in design | Not a production lockfile |
| Integration experiments | `app.py`, `azure_runtime.py`, `multi_agent.py`, `rag_demo.py`, `graph_rag_demo.py`, `postgres_demo.py` in Azure experiment repo | Historical | Working examples for preferred Azure OpenAI/Embeddings, AI Search, Cosmos Gremlin, PostgreSQL, Entra/Managed Identity, Container Apps/ACR | REFERENCE only; independently design implementation | Cloud PostgreSQL egress remains unresolved; local development feasibility is separate and not disproven |

## Agent collaboration and isolation

| Asset/capability | Verified source | Status | Classification / adaptation | Gap/restriction |
|---|---|---|---|---|
| Codex CLI and agent tooling | Current session runtime exposes Codex tools and collaboration APIs | Available in this session | REUSE when useful | Cross-session autonomous coordination is not established |
| AgentKit skills | `/home/thuannp6/.agents/skills/` | Installed skill catalog includes scout, plan, cook, research, test, code review, worktree, context engineering | REFERENCE and select relevant skill per task | Skill availability does not grant access or authority |
| Historical profile metadata | `/home/thuannp6/development/nl2sql-unified/.codex/config.toml`, `.codex/agents/*.toml` | Present, not reproduced | REFERENCE only for capability lessons | Do not copy profiles/credentials/authentication/permissions or T0-T6 roster; inspect non-secret metadata only as needed |
| Hooks and shared-state behavior | Historical repository AgentKit metadata/configuration | Not fully verified | REFERENCE | Hook behavior and worktree/shared-state limitations remain to be documented from safe metadata |
| Evaluator isolation | No isolated evaluator execution boundary established in this workspace | Not available/verified | Must keep engineering work to shareable metadata | No self-granted evaluator access; request independent evaluator for restricted checks |

## Evidence gaps before P2

1. Confirm exact SRS/design/plan revisions and current ownership.
2. Hash-check canonical `i1-financial-v1` manifest and count/category totals; identify final reviewed semantic decisions and schema dependencies.
3. Locate exact source dataset, PostgreSQL dump, DDL, init/conversion scripts, and licensing evidence.
4. Verify full Financial graph labels/properties/edge semantics, IDs, transforms, loader/verification manifests and retrieval/join closure from sanitized sources.
5. Obtain an evaluator-approved shareable D01-D05 contract and benchmark count/acceptance manifest; retain custody of raw cases.
6. Confirm current collaboration tools, profile aliases, hook behavior and whether any evaluator-isolated execution environment exists.
7. Record PostgreSQL cloud egress finding separately from local setup feasibility.
