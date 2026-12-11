"""Transactional administration and read-only run measurements."""
from dataclasses import asdict
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.application.measurement import summarize_durations, summarize_usage
from app.contracts.models import RunRecord, TraceSpan, Usage
from app.persistence.schema import Run, Span, UsageRow
from app.product.admin.cost import Estimate, Price, aggregate_estimates, estimate_run
from app.product.admin.schema import AdminSettings, PriceRecord
from app.product.auth import require_admin
from app.product.schema import Admission, AuditEvent, Settings, User


def _user(user):
    return {"id": str(user.id), "email": user.email, "display_name": user.display_name, "role": user.role,
            "status": user.status, "credits": user.credits, "created_at": user.created_at}


def _audit(session, actor, action, subject=None, details=None):
    session.add(AuditEvent(id=uuid4(), actor_id=actor.user_id, subject_id=subject,
                           action=action, details=details or {}, created_at=datetime.now(UTC)))


def _run(row, user=None):
    action = row.terminal_action
    outcome = ("answer" if row.status == "COMPLETED" and action == "ANSWER" else
               "refused" if row.status == "COMPLETED" and action == "REFUSE" else
               "failed" if row.status == "FAILED" else
               "other_completed" if row.status == "COMPLETED" else row.status.lower())
    return {"run_id": str(row.run_id), "user_id": row.owner_id, "status": row.status,
            "question": row.context.get("original_question"),
            "user_email": user.email if user else None,
            "user_display_name": user.display_name if user else None,
            "outcome": outcome, "engine": row.context.get("engine"),
            "created_at": row.created_at, "completed_at": row.completed_at,
            "outcome_reason": row.outcome_reason, "error": row.error}


def _token_total(measurements, field, kind=None):
    applicable = [attempt for item in measurements for attempt in item["attempts"]
                  if (kind is None or attempt["kind"] == kind)
                  and (field != "output_tokens" or attempt["kind"] != "embedding")]
    known = [attempt[field] for attempt in applicable if attempt[field] is not None]
    uncertain = any(
        item["missing_usage_events"] or item["usage"]["incomplete_invocations"]
        or item["usage"]["unknown_kind_invocations"]
        or item["usage"]["unknown_status_attempts"]
        for item in measurements
    ) or any(attempt[field] is None or attempt["kind"] not in ("chat", "embedding")
             for attempt in applicable)
    return {"value": sum(known) if known else None,
            "completeness": "unavailable" if not known else "partial" if uncertain else "complete"}


class AdminService:
    def __init__(self, engine, supported_engines, *, effective_runtime_verified=False, evidence_manager=None):
        self.sessions = async_sessionmaker(engine, expire_on_commit=False)
        self.supported_engines = frozenset(supported_engines)
        self.effective_runtime_verified = effective_runtime_verified
        if evidence_manager is None:
            from app.application.run_manager import RunManager
            from app.persistence.store import Store
            evidence_manager = RunManager(Store(engine), {}, {})
        self.evidence_manager = evidence_manager

    async def _actor(self, session, principal, *, lock=False):
        require_admin(principal)
        statement = select(User).where(User.id == principal.user_id)
        if lock:
            statement = statement.with_for_update()
        user = await session.scalar(statement)
        if user is None or user.role != "ADMIN" or user.status != "ACTIVE":
            raise HTTPException(403, "Administrator required")

    async def _lock_settings(self, session):
        await session.execute(insert(Settings).values(id=1, admission_enabled=False,
                              bootstrap_user_id=None).on_conflict_do_nothing())
        return await session.scalar(select(Settings).where(Settings.id == 1).with_for_update())

    async def users(self, principal, *, limit=50, offset=0, status=None, role=None, search=None):
        async with self.sessions() as session:
            await self._actor(session, principal)
            query = select(User)
            if status:
                query = query.where(User.status == status)
            if role:
                query = query.where(User.role == role)
            if search:
                query = query.where(User.email.ilike("%" + search + "%"))
            total = await session.scalar(select(func.count()).select_from(query.subquery()))
            rows = (await session.scalars(query.order_by(User.created_at, User.id).offset(offset).limit(limit))).all()
            return {"total": total, "items": [_user(u) for u in rows]}

    async def user(self, principal, user_id):
        async with self.sessions() as session:
            await self._actor(session, principal)
            user = await session.get(User, user_id)
            if user is None:
                raise HTTPException(404, "User not found")
            return _user(user)

    async def change_user(self, principal, user_id, *, role=None, status=None,
                          credits=None, credit_delta=None, reason=None):
        if role is not None and role not in ("ADMIN", "USER"):
            raise HTTPException(422, "Invalid role")
        if status is not None and status not in ("PENDING", "ACTIVE", "DISABLED", "REMOVED"):
            raise HTTPException(422, "Unsupported status")
        if credits is not None and credit_delta is not None:
            raise HTTPException(422, "Specify either credits or delta")
        async with self.sessions.begin() as session:
            await self._lock_settings(session)
            await self._actor(session, principal, lock=True)
            user = await session.scalar(select(User).where(User.id == user_id).with_for_update())
            if user is None:
                raise HTTPException(404, "User not found")
            if user.status == "REMOVED":
                raise HTTPException(409, "Removed account cannot be modified")
            if user.status == "DISABLED" and status == "PENDING":
                raise HTTPException(409, "Reactivate the account explicitly")
            if user.id == principal.user_id and (role is not None or status is not None):
                raise HTTPException(409, "Cannot change own role or status")
            old = _user(user)
            new_role = role or user.role
            new_status = status or user.status
            if new_role == "ADMIN" and new_status == "PENDING":
                if role == "ADMIN" and status is None:
                    new_status = "ACTIVE"
                else:
                    raise HTTPException(422, "Administrators cannot be pending")
            if user.role == "ADMIN" and new_role == "USER" and status is None and new_status == "ACTIVE":
                new_status = "PENDING"
            if user.role == "ADMIN" and user.status == "ACTIVE" and (new_role != "ADMIN" or new_status != "ACTIVE"):
                count = await session.scalar(select(func.count()).select_from(User).where(
                    User.role == "ADMIN", User.status == "ACTIVE"))
                if count <= 1:
                    raise HTTPException(409, "Last active administrator")
            new_credits = credits if credits is not None else user.credits + (credit_delta or 0)
            if new_credits < 0 or new_credits > 2147483647:
                raise HTTPException(422, "Invalid credit balance")
            user.role, user.status, user.credits = new_role, new_status, new_credits
            changes = {key: {"before": old[key], "after": getattr(user, key)}
                       for key in ("role", "status", "credits") if old[key] != getattr(user, key)}
            if changes:
                if "credits" in changes:
                    changes["reason"] = reason.strip() if reason and reason.strip() else None
                _audit(session, principal, "admin.user.update", user.id, changes)
            return _user(user)

    async def credit_activity(self, principal, user_id, *, owner_only=False):
        from app.product.auth import require_active
        async with self.sessions() as session:
            if owner_only:
                require_active(principal)
                if principal.user_id != user_id:
                    raise HTTPException(404, "User not found")
                current = await session.get(User, user_id)
                if current is None or current.status not in ("ACTIVE", "PENDING"):
                    raise HTTPException(403, "Account unavailable")
            else:
                await self._actor(session, principal)
            user = await session.get(User, user_id)
            if user is None:
                raise HTTPException(404, "User not found")
            events = []
            if user.initial_credit_grant is not None:
                events.append({"kind": "initial", "delta": user.initial_credit_grant,
                               "created_at": user.created_at, "reason": None})
            rows = (await session.scalars(select(Run).join(Admission, Admission.run_id == Run.run_id)
                                           .where(Admission.user_id == user_id))).all()
            events.extend({"kind": "admission", "delta": -1, "created_at": row.created_at,
                           "run_id": str(row.run_id), "reason": None} for row in rows)
            audits = (await session.scalars(select(AuditEvent).where(AuditEvent.subject_id == user_id,
                                               AuditEvent.action == "admin.user.update"))).all()
            for audit in audits:
                change = audit.details.get("credits")
                if change:
                    events.append({"kind": "adjustment", "delta": change["after"] - change["before"],
                                   "created_at": audit.created_at, "reason": audit.details.get("reason")})
            events.sort(key=lambda event: event["created_at"], reverse=True)
            return {"items": events, "initial_grant_known": user.initial_credit_grant is not None}

    async def settings(self, principal):
        async with self.sessions() as session:
            await self._actor(session, principal)
            shared = await session.get(Settings, 1)
            config = await session.get(AdminSettings, 1)
            consumed = await session.scalar(select(func.count()).select_from(Admission))
            return {"admission_enabled": shared.admission_enabled if shared else False,
                    "initial_credits": config.initial_credits if config else 30,
                    "enabled_engines": config.enabled_engines if config else [],
                    "admission_limit": config.admission_limit if config else 300,
                    "concurrent_run_limit": config.concurrent_run_limit if config else 5,
                    "admission_consumed": consumed,
                    "supported_engines": sorted(self.supported_engines),
                    "effective_runtime_verified": self.effective_runtime_verified,
                    "configuration_source": "persisted" if config else "defaults"}

    async def change_settings(self, principal, *, admission_enabled=None, initial_credits=None,
                              enabled_engines=None, admission_limit=None, concurrent_run_limit=None):
        if initial_credits is not None and not 0 <= initial_credits <= 2147483647:
            raise HTTPException(422, "Invalid initial credits")
        if concurrent_run_limit is not None and not 1 <= concurrent_run_limit <= 5:
            raise HTTPException(422, "Concurrent run limit must be between 1 and 5")
        if enabled_engines is not None and (len(set(enabled_engines)) != len(enabled_engines)
                or not set(enabled_engines) <= self.supported_engines):
            raise HTTPException(422, "Unsupported engines")
        async with self.sessions.begin() as session:
            shared = await self._lock_settings(session)
            await self._actor(session, principal, lock=True)
            config = await session.get(AdminSettings, 1)
            if config is None:
                config = AdminSettings(id=1, initial_credits=30, enabled_engines=[], admission_limit=300, concurrent_run_limit=5)
                session.add(config)
            if admission_limit is not None and (admission_limit < config.admission_limit or admission_limit > 2147483647):
                raise HTTPException(422, "Admission limit may only increase")
            before = {"admission_enabled": shared.admission_enabled,
                      "initial_credits": config.initial_credits, "enabled_engines": config.enabled_engines,
                      "admission_limit": config.admission_limit, "concurrent_run_limit": config.concurrent_run_limit}
            if admission_enabled is not None:
                shared.admission_enabled = admission_enabled
            if initial_credits is not None:
                config.initial_credits = initial_credits
            if enabled_engines is not None:
                config.enabled_engines = sorted(enabled_engines)
            if admission_limit is not None:
                config.admission_limit = admission_limit
            if concurrent_run_limit is not None:
                config.concurrent_run_limit = concurrent_run_limit
            after = {"admission_enabled": shared.admission_enabled,
                     "initial_credits": config.initial_credits, "enabled_engines": config.enabled_engines,
                     "admission_limit": config.admission_limit, "concurrent_run_limit": config.concurrent_run_limit}
            if before != after:
                _audit(session, principal, "admin.settings.update", details={"before": before, "after": after})
            return after

    async def add_price(self, principal, price: Price):
        if price.provider != "azure":
            raise HTTPException(422, "Azure price required")
        async with self.sessions.begin() as session:
            await self._lock_settings(session)
            await self._actor(session, principal, lock=True)
            if await session.get(PriceRecord, price.version):
                raise HTTPException(409, "Price version already exists")
            duplicate_effective = await session.scalar(select(PriceRecord.version).where(
                PriceRecord.provider == price.provider, PriceRecord.model == price.model,
                PriceRecord.deployment == price.deployment, PriceRecord.category == price.category,
                PriceRecord.effective_at == price.effective_at).limit(1))
            if duplicate_effective:
                raise HTTPException(409, "Price effective time already exists")
            existing = await session.scalar(select(PriceRecord.version).where(
                PriceRecord.provider == price.provider, PriceRecord.model == price.model,
                PriceRecord.deployment == price.deployment, PriceRecord.category == price.category).limit(1))
            if existing and price.effective_at < datetime.now(UTC):
                raise HTTPException(409, "Historical pricing cannot be revised")
            session.add(PriceRecord(**asdict(price)))
            _audit(session, principal, "admin.price.create", details={"version": price.version})
        return asdict(price)

    @staticmethod
    async def _prices(session):
        rows = (await session.scalars(select(PriceRecord))).all()
        return [Price(**{key: tuple(value) if key == "meter_ids" and value is not None else value
                         for key in Price.__dataclass_fields__
                         for value in [getattr(row, key)]}) for row in rows]

    @staticmethod
    def _run_query(*, user_id=None, engine=None, status=None, outcome=None, start=None, end=None, search=None):
        query = select(Run).where(select(Admission.run_id).where(Admission.run_id == Run.run_id).exists())
        if search:
            query = query.where(Run.context["original_question"].as_string().ilike("%" + search + "%"))
        if user_id:
            query = query.where(Run.owner_id == str(user_id))
        if engine:
            query = query.where(Run.context["engine"].as_string() == engine)
        if status:
            query = query.where(Run.status == status)
        if outcome == "answer":
            query = query.where(Run.status == "COMPLETED", Run.terminal_action == "ANSWER")
        elif outcome == "refused":
            query = query.where(Run.status == "COMPLETED", Run.terminal_action == "REFUSE")
        elif outcome == "failed":
            query = query.where(Run.status == "FAILED")
        if start:
            query = query.where(Run.created_at >= start)
        if end:
            query = query.where(Run.created_at < end)
        return query

    async def runs(self, principal, *, limit=50, offset=0, **filters):
        async with self.sessions() as session:
            await self._actor(session, principal)
            query = self._run_query(**filters)
            total = await session.scalar(select(func.count()).select_from(query.subquery()))
            rows = (await session.scalars(query.order_by(Run.created_at.desc(), Run.run_id)
                                          .offset(offset).limit(limit))).all()
            users = {str(u.id): u for u in (await session.scalars(select(User))).all()}
            return {"total": total, "items": [_run(row, users.get(row.owner_id)) for row in rows]}

    async def _measurement(self, session, row, prices):
        span_rows = (await session.scalars(select(Span).where(Span.run_id == row.run_id))).all()
        usage_rows = (await session.scalars(select(UsageRow).where(UsageRow.run_id == row.run_id))).all()
        spans = [TraceSpan.model_validate(s.data) for s in span_rows]
        usages = [Usage.model_validate(u.data) for u in usage_rows]
        attempt_ids = {str(u.invocation_id) for u in usages}
        missing_events = any(e.name == "attempt" and e.payload.get("invocation_id") not in attempt_ids
                             for s in spans if s.operation == "model.invoke" for e in s.events)
        complete = row.status in ("COMPLETED", "FAILED") and not missing_events
        estimate = estimate_run(row.run_id, spans, usages, prices, evidence_complete=complete)
        record = RunRecord(context=row.context, status=row.status, initial_action=row.initial_action,
                           terminal_action=row.terminal_action, outcome_reason=row.outcome_reason,
                           created_at=row.created_at, completed_at=row.completed_at)
        durations = summarize_durations(record, spans, row.completed_at or datetime.now(UTC))
        usage = summarize_usage(spans, usages).model_dump(mode="json")
        # Cost is calculated from versioned T4 prices, not legacy adapter fields.
        for key in ("estimated_cost", "pricing_versions", "unknown_cost_attempts"):
            usage.pop(key)
        usage["complete"] = complete and bool(spans) and usage["incomplete_invocations"] == 0 and usage["unknown_kind_invocations"] == 0 and usage["unknown_kind_attempts"] == 0 and usage["unknown_status_attempts"] == 0 and usage["unknown_input_token_attempts"] == 0 and usage["unknown_output_token_attempts"] == 0 and usage["unknown_cached_token_attempts"] == 0
        if not complete or not any(s.operation == "model.invoke" for s in spans):
            for key in ("input_tokens", "output_tokens", "cached_tokens"):
                usage[key] = None
        try:
            owner = await session.get(User, UUID(row.owner_id))
        except ValueError:
            owner = None
        attempts = []
        by_id = {span.span_id: span for span in spans if span.operation == "model.invoke"}
        for attempt in usages:
            span = by_id.get(attempt.span_id)
            amount = estimate_run(row.run_id, [span] if span else [], [attempt], prices, evidence_complete=True)
            attempts.append({"invocation_id": str(attempt.invocation_id), "model": attempt.model,
                             "deployment": attempt.deployment, "status": attempt.status,
                             "kind": span.attributes.get("kind") if span else None,
                             "input_tokens": attempt.input_tokens, "output_tokens": attempt.output_tokens,
                             "cached_tokens": attempt.cached_tokens, "cost": asdict(amount)})
        category_usage = {}
        for kind in ("chat", "embedding"):
            selected = [span for span in by_id.values() if span.attributes.get("kind") == kind]
            ids = {span.span_id for span in selected}
            summary = summarize_usage(selected, [entry for entry in usages if entry.span_id in ids])
            category_usage[kind] = {"input_tokens": summary.input_tokens if selected else None,
                                    "output_tokens": summary.output_tokens if selected and kind == "chat" else None,
                                    "attempts": len([entry for entry in usages if entry.span_id in ids])}
        usage["by_category"] = category_usage
        return {"run": _run(row, owner), "usage": usage, "attempts": attempts,
                "durations": durations.model_dump(mode="json"), "cost": asdict(estimate),
                "missing_usage_events": missing_events,
                "evidence": [{"span_id": str(s.span_id), "operation": s.operation,
                              "component": s.component, "kind": s.attributes.get("kind") if s.operation == "model.invoke" else None, "status": s.status,
                              "started_at": s.started_at, "ended_at": s.ended_at,
                              "error_code": s.error.code if s.error else None} for s in spans]}

    async def run_detail(self, principal, run_id, *, owner_only=False):
        async with self.sessions() as session:
            if owner_only:
                from app.product.auth import require_active
                require_active(principal)
                user = await session.get(User, principal.user_id)
                if user is None or user.status not in ("ACTIVE", "PENDING"):
                    raise HTTPException(403, "Account unavailable")
            else:
                await self._actor(session, principal)
            query = self._run_query().where(Run.run_id == run_id)
            if owner_only:
                query = query.where(Run.owner_id == principal.owner_id,
                    select(Admission.run_id).where(Admission.run_id == Run.run_id,
                        Admission.user_id == principal.user_id, Admission.deleted_at.is_(None)).exists())
            row = await session.scalar(query)
            if row is None:
                raise HTTPException(404, "Run not found")
            result = await self._measurement(session, row, await self._prices(session))
            owner_id = row.owner_id
        if not owner_only:
            from app.product.evidence.service import execution_evidence
            result['execution_evidence'] = await execution_evidence(self.evidence_manager, owner_id, run_id)
        return result

    async def overview(self, principal, *, start=None, end=None, user_id=None, engine=None):
        async with self.sessions() as session:
            await self._actor(session, principal)
            users = await session.scalar(select(func.count()).select_from(User))
            active = await session.scalar(select(func.count()).select_from(User).where(User.status == "ACTIVE"))
            rows = (await session.scalars(self._run_query(start=start, end=end, user_id=user_id,
                                                         engine=engine))).all()
            prices = await self._prices(session)
            measurements = [await self._measurement(session, row, prices) for row in rows]
            outcomes, engines = {}, {}
            durations = []
            observations = {}
            for item in measurements:
                for span in item["evidence"]:
                    if span["status"] not in ("success", "error") or span["ended_at"] is None:
                        continue
                    if span["operation"] == "model.invoke":
                        dependency = span["kind"] if span["kind"] in ("chat", "embedding") else None
                    else:
                        dependency = span["component"] if span["component"] in ("sql", "retrieval") else None
                    if dependency and (dependency not in observations or span["ended_at"] > observations[dependency]["observed_at"]):
                        observations[dependency] = {"status": span["status"], "observed_at": span["ended_at"]}
                run = item["run"]
                outcomes[run["outcome"]] = outcomes.get(run["outcome"], 0) + 1
                name = run["engine"] or "unknown"
                engines[name] = engines.get(name, 0) + 1
                duration = item["durations"]["processing_seconds"]
                if duration is not None:
                    durations.append(duration)
            durations.sort()
            def percentile(p):
                if not durations:
                    return None
                from math import ceil
                return durations[max(0, ceil(len(durations) * p) - 1)]
            usage_fields = ("chat_invocations", "chat_attempts", "embedding_invocations",
                            "embedding_attempts", "failed_attempts", "retries")
            counts = {key: sum(item["usage"][key] for item in measurements) for key in usage_fields}
            counts["complete_runs"] = sum(item["usage"]["complete"] for item in measurements)
            counts["total_runs"] = len(measurements)
            counts["by_category"] = {}
            for kind in ("chat", "embedding"):
                counts["by_category"][kind] = {}
                for key in ("input_tokens", "output_tokens"):
                    result = _token_total(measurements, key, kind)
                    counts["by_category"][kind][key] = result["value"]
                    counts["by_category"][kind][key + "_completeness"] = result["completeness"]
            tokens = {}
            for key in ("input_tokens", "output_tokens", "cached_tokens"):
                result = _token_total(measurements, key)
                tokens[key] = result["value"]
                tokens[key + "_completeness"] = result["completeness"]
            estimates = [Estimate(**(item["cost"] | {"provenance": tuple(
                Price(**(p | {"meter_ids": tuple(p["meter_ids"]) if p.get("meter_ids") is not None else None}))
                for p in item["cost"]["provenance"])})) for item in measurements]
            return {"users": {"total": users, "active": active}, "questions": len(rows),
                    "outcomes": outcomes, "engines": engines, "usage": counts | tokens,
                    "processing_seconds": {"mean": sum(durations) / len(durations) if durations else None,
                                           "p50": percentile(.5), "p95": percentile(.95),
                                           "known_runs": len(durations), "total_runs": len(rows)},
                    "cost": asdict(aggregate_estimates(estimates)),
                    "dependency_health": {name: observations.get(name, {"status": "unknown", "observed_at": None})
                                          for name in ("chat", "embedding", "sql", "retrieval")}}

    async def costs(self, principal, *, group_by="day", start=None, end=None, user_id=None, engine=None):
        async with self.sessions() as session:
            await self._actor(session, principal)
            rows = (await session.scalars(self._run_query(start=start, end=end, user_id=user_id,
                                                         engine=engine))).all()
            prices = await self._prices(session)
            groups = {}
            for row in rows:
                item = await self._measurement(session, row, prices)
                c = item["cost"]
                estimate = Estimate(**(c | {"provenance": tuple(Price(**(p | {"meter_ids": tuple(p["meter_ids"]) if p.get("meter_ids") is not None else None}))
                    for p in c["provenance"])}))
                if group_by == "category":
                    for category in ("chat", "embedding"):
                        amount = getattr(estimate, category + "_usd")
                        if amount is None and estimate.completeness == "complete":
                            from decimal import Decimal
                            amount = Decimal(0)
                        category_estimate = Estimate(
                            estimate.completeness if amount is not None else "unknown", amount,
                            amount if category == "chat" else None,
                            amount if category == "embedding" else None,
                            estimate.unknown_attempts,
                            tuple(p for p in estimate.provenance if p.category == category))
                        groups.setdefault(category, []).append(category_estimate)
                else:
                    key = (row.created_at.astimezone(UTC).date().isoformat() if group_by == "day"
                           else row.owner_id if group_by == "user" else row.context.get("engine") or "unknown")
                    groups.setdefault(key, []).append(estimate)
            return {"group_by": group_by, "items": [{"key": key, "runs": len(values),
                    "cost": asdict(aggregate_estimates(values))}
                    for key, values in sorted(groups.items())],
                    "cost_kind": "estimated_ai_consumption_usd"}
