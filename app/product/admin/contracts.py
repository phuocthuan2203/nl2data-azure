"""T4 integration contract for the coordinator and T3.

Composition: mount api.router, set app.state.product_admin_service =
AdminService(async_engine, supported_engines), and override api.current_principal
with the verified T1 principal dependency. The default identity dependency fails
closed. The admin service rechecks persisted role and status. Owner usage checks
persisted active status and applies the owner filter in SQL.

HTTP requests and responses (all timestamps UTC ISO-8601, money decimal strings):
- GET /api/admin/users?limit=&offset=&status=&role=&search= returns {total,items};
  items contain id, email, role, status, credits, created_at. GET /{id} returns
  one item. PATCH /{id} accepts role, status, credits or credit_delta; audit and
  balance update commit together. Removed users and reactivation are forbidden.
- GET/PATCH /api/admin/settings: PATCH accepts admission_enabled, initial_credits,
  enabled_engines. GET additionally returns supported_engines and
  effective_runtime_verified; the latter remains false until T0 integrates T1/T2.
- GET/POST /api/admin/prices lists and appends immutable price versions. The first price for a model and
  deployment may be historical; later versions must be future-effective. POST requires provider, model, deployment, category, currency,
  billing_unit_tokens, input_rate, optional output_rate/cached_input_rate, source,
  version, effective_at, region and deployment_type. No price is preloaded.
- GET /api/admin/runs?limit=&offset=&user_id=&engine=&status=&outcome=&start=&end= returns
  {total,items}; GET /{id} adds usage, durations, cost and sanitized span evidence.
  Only product_admissions-linked runs count. start is inclusive, end exclusive.
  Outcomes: completed ANSWER=answer, completed REFUSE=refused, FAILED=failed;
  other completed runs remain other_completed. WAITING denotes clarification.
- GET /api/admin/overview and /api/admin/usage return users, questions, outcomes,
  engines, usage, processing_seconds, cost and dependency_health. Period/user/
  engine filters apply to runs, not the global user totals. Processing mean and
  nearest-rank p50/p95 include only runs with complete transition evidence;
  known_runs and total_runs expose coverage. Dependency status is the latest recorded operation outcome, not a live probe;
  status is unknown without evidence and observed_at is its end timestamp.
- GET /api/admin/costs?group_by=day|user|engine|category&start=&end=&user_id=&engine=
  returns {group_by,items,cost_kind}; each item contains key, runs and cost.
  Day uses UTC run creation date. Category amounts are known subtotals; unknown
  usage is conservatively reflected in both category completeness states.
- GET /api/runs/{id}/usage returns {run_id,usage,durations,cost} to the active
  owner only, with 404 for another owner's run.

Cost is estimated AI consumption, not Azure billing. Each cost object contains
completeness (complete/partial/unknown), known_subtotal_usd, chat_usd,
embedding_usd, unknown_attempts and provenance. Null means unavailable;
zero means measured zero. Prices are selected by model, deployment, category and
span start, and include source, effective date, region and deployment type. A
price change during one span makes that attempt unknown because the current
evidence does not contain a trustworthy attempt start time.
Run usage reads llm_usage and trace_spans across all lifecycle segments; usage
counters report known observed attempts and completeness. Retries are attempts
beyond the first per model span. Latencies are seconds; tokens are counts.
All administrative endpoints require ACTIVE ADMIN and read persisted authority.
Validation errors use 422, denied access uses 403, missing or foreign runs use 404,
and policy conflicts use 409. Missing composition fails closed with 503.

Required T0 integration: merge the 0030 migration branch with T1/T2 migration
heads; connect T1's initial credit creation to product_admin_settings while
holding product_settings first; have T2 admission validate enabled_engines under
the same settings lock; provide trusted identity override and compose router;
verify runtime evidence records every attempt and terminal spans. Back up before
migration. Price configuration must be supplied after owner verifies Azure model
version, region, deployment type, billing unit and rates. No runtime or Azure
configuration is changed by these interfaces.
"""
