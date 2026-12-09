"""Deterministic MAF workflow for Proposed execution and independent validation."""

import asyncio
import json
import re
from uuid import uuid4

from agent_framework import WorkflowBuilder, WorkflowContext, executor
from pglast import prettify
from pglast.parser import ParseError

from app.contracts.models import ExecutionStatus, ResultRecord, RetrievalRequest, SqlRequest
from app.knowledge.context import default_count_tokens, knowledge_payload, knowledge_tokens

from .models import (
    DIMENSIONS, Candidate, CorrectionFeedback, Decision, Execution, ExecutionBoard, SemanticRequirement, Validation,
    ValidationRecord, Verdict,
)


def _canonical_sql(sql):
    try:
        return prettify(sql)
    except ParseError:
        return sql.strip()


def _correctable(outcome):
    # SQLSTATE classes 22 and 42 identify query/data errors, not connectivity failures.
    return (outcome.status == ExecutionStatus.EXECUTION_ERROR and outcome.error is not None
            and outcome.error.code[:2] in {"22", "42"} and len(outcome.error.code) == 5)


# Only complete, affirmative output contracts are interpreted without a model.
_OUTPUT_TYPE = re.compile(
    r"output column ([a-z_][a-z_0-9]*) must be of type "
    r"(date|timestamp|timestamptz|text|boolean|integer|bigint|numeric)", re.IGNORECASE)
_ONLY_OUTPUT_TYPE = re.compile(
    r"the output column must be of type "
    r"(date|timestamp|timestamptz|text|boolean|integer|bigint|numeric)", re.IGNORECASE)
_TYPE_ALIASES = {"bool": "boolean", "int4": "integer", "int8": "bigint", "decimal": "numeric",
                 "timestamp without time zone": "timestamp", "timestamp with time zone": "timestamptz"}
_KNOWN_TYPES = {"date", "timestamp", "timestamptz", "text", "boolean", "integer", "bigint", "numeric"}


def _output_type_conflicts(question, interactions, result):
    requirements = {}
    anonymous = set()
    for text in (question, *(i.reply for i in interactions if i.reply)):
        for clause in re.split(r"[.;!?\n]", text):
            match = _OUTPUT_TYPE.fullmatch(clause.strip())
            if match:
                name, expected = (part.casefold() for part in match.groups())
                requirements.setdefault(name, set()).add(expected)
            match = _ONLY_OUTPUT_TYPE.fullmatch(clause.strip())
            if match:
                anonymous.add(match.group(1).casefold())
    if len(result.columns) == 1 and anonymous:
        name = result.columns[0].name
        possible_named = requirements.get(name.casefold(), set())
        requirements.setdefault(name, set()).update(anonymous | possible_named)
    conflicts = []
    for name, expected_types in requirements.items():
        columns = [c for c in result.columns if c.name == name]
        if len(expected_types) != 1 or len(columns) != 1:
            continue
        expected = next(iter(expected_types))
        actual = columns[0].database_type.strip().casefold()
        actual = _TYPE_ALIASES.get(actual, actual)
        if actual in _KNOWN_TYPES and actual != expected:
            conflicts.append((name, expected, actual))
    return conflicts


def merge_knowledge(previous, retrieval, *, max_items, token_budget, count_tokens):
    """Select complete dependency closures, prioritizing the latest retrieval."""
    all_items = (*retrieval.items, *previous.items)
    knowledge_payload(all_items)  # Conflicting content must never be silently merged.
    by_id = {item.knowledge_id: item for item in reversed(all_items)}
    selected, limits = {}, list(dict.fromkeys((*previous.limits_reached, *retrieval.limits_reached)))

    def closure(root):
        group, visiting = {}, set()
        def visit(key):
            if key in group:
                return
            if key in visiting:
                raise ValueError("Cyclic knowledge dependency")
            if key not in by_id:
                raise KeyError(key)
            visiting.add(key)
            obj = by_id[key]
            for rel in obj.relationships:
                if rel.relation == "depends_on" and rel.source_id == key:
                    visit(rel.target_id)
            visiting.remove(key)
            group[key] = obj
        visit(root)
        return group

    for item in all_items:
        if item.knowledge_id in selected:
            continue
        try:
            group = closure(item.knowledge_id)
        except KeyError as exc:
            limits.append(f"context_missing_dependency:{item.knowledge_id}:{exc.args[0]}")
            continue
        combined = {**selected, **group}
        if len(combined) > max_items or knowledge_tokens(tuple(combined.values()), count_tokens) > token_budget:
            limits.append(f"context_dropped:{item.knowledge_id}")
            continue
        selected = combined
    return retrieval.model_copy(update={"items": tuple(selected.values()),
        "limits_reached": tuple(dict.fromkeys(limits))})


class ProposedOrchestrator:
    def __init__(self, interpreter, planner, retriever, executor, recorder, persistence,
                 schema, *, validator=None, max_items=20, token_budget=4000):
        self.interpreter, self.planner, self.validator = interpreter, planner, validator
        self.retriever, self.executor = retriever, executor
        self.recorder, self.persistence = recorder, persistence
        self.schema, self.max_items, self.token_budget = schema, max_items, token_budget

    async def run(self, context, previous_board=None):
        if self.recorder.run_id != context.run_id:
            raise ValueError("recorder belongs to another run")
        board = (previous_board.model_copy(update={"interactions": context.interactions,
                   "stage": "created", "feedback": None, "selected_result": None,
                   "terminal_message": None})
                 if previous_board else ExecutionBoard(run_id=context.run_id,
                     original_question=context.original_question, interactions=context.interactions))
        prior_candidate_count = len(board.sql_candidates)
        plan_requirements = []
        stage = "interpreter"
        common = {"question": context.original_question,
                  "history": [i.model_dump(mode="json") for i in context.interactions]}
        quota = min(2, context.profile.max_correction_attempts)
        try:
            async with asyncio.timeout(context.profile.processing_timeout_seconds):
                async with self.recorder.span("proposed.workflow", attributes={
                    "target": context.target, "knowledge_version": context.profile.knowledge_version
                }) as span:
                    board = board.model_copy(update={"evidence_span_ids": board.evidence_span_ids + (span.span_id,)})

                    async def save_execution(current, *, final, selected=False):
                        execution = current.execution_outcomes[-1]
                        candidate = next(c for c in current.sql_candidates
                                         if c.candidate_id == execution.candidate_id)
                        await self.persistence.save_result(ResultRecord(result_id=execution.result_id,
                            run_id=context.run_id, candidate_id=candidate.candidate_id, sql=candidate.sql,
                            outcome=execution.outcome, is_final_candidate=final, is_selected=selected,
                            is_delivered=False), span_id=execution.evidence_span_id or span.span_id)

                    def queue_correction(current, feedback):
                        nonlocal board
                        if current.corrections_used >= quota:
                            board = current.model_copy(update={"stage": "failed:correction_exhausted",
                                                               "feedback": feedback})
                        else:
                            board = current.model_copy(update={"stage": "correct",
                                "corrections_used": current.corrections_used + 1, "feedback": feedback})
                            span.event("correction", {"candidate_id": str(feedback.candidate_id),
                                "result_id": str(feedback.result_id), "attempt": board.corrections_used,
                                "source": feedback.source, "feedback": feedback.model_dump(mode="json")})
                        return board

                    def previous_validation(current):
                        if not current.validation_records:
                            return None
                        record = current.validation_records[-1]
                        if any(c.candidate_id == record.candidate_id
                               for c in current.sql_candidates[prior_candidate_count:]):
                            return record.assessment
                        return None

                    @executor(id="interpret", input=ExecutionBoard, output=ExecutionBoard)
                    async def interpret(current, workflow_context: WorkflowContext):
                        nonlocal board, stage
                        stage = "interpreter"
                        interpreter_input = dict(common)
                        if current.active_knowledge_context:
                            interpreter_input["existing_knowledge"] = [
                                {"knowledge_id": item.knowledge_id, "content": item.content}
                                for item in current.active_knowledge_context.items]
                        intent = await self.interpreter.run(interpreter_input)
                        board = current.model_copy(update={"stage": "interpreted", "intent_assessment": intent})
                        span.event("interpretation", {"assessment": intent.model_dump(mode="json")})
                        if intent.decision != Decision.PROCEED:
                            board = board.model_copy(update={"stage": intent.decision.value.lower(),
                                                             "terminal_message": intent.reason})
                        await workflow_context.send_message(board)

                    @executor(id="retrieve", input=ExecutionBoard, output=ExecutionBoard)
                    async def retrieve(current, workflow_context: WorkflowContext):
                        nonlocal board, stage
                        stage = "retrieval"
                        needs = (current.feedback.missing_knowledge if current.feedback
                                 else current.intent_assessment.knowledge_needs)
                        retrieval = await self.retriever.retrieve(RetrievalRequest(
                            question=context.original_question, history=context.interactions,
                            target=context.target, knowledge_version=context.profile.knowledge_version,
                            needs=needs, max_items=self.max_items, token_budget=self.token_budget))
                        if current.active_knowledge_context:
                            active = merge_knowledge(current.active_knowledge_context, retrieval,
                                max_items=self.max_items, token_budget=self.token_budget,
                                count_tokens=getattr(self.retriever, "count_tokens", default_count_tokens))
                        else:
                            active = retrieval
                        # Normalize once so planner and validator see the same unique items.
                        knowledge_payload(active.items)  # Reject conflicting duplicates.
                        unique = {}
                        for item in active.items:
                            unique.setdefault(item.knowledge_id, item)
                        unique_items = tuple(unique.values())
                        active = active.model_copy(update={"items": unique_items})
                        if knowledge_tokens(active.items, getattr(self.retriever, "count_tokens", default_count_tokens)) > self.token_budget:
                            raise ValueError("Knowledge exceeds retrieval budget")
                        board = current.model_copy(update={"stage": "retrieved",
                            "retrieved_knowledge": current.retrieved_knowledge + (retrieval,),
                            "active_knowledge_context": active})
                        span.event("retrieval", {"knowledge_ids": [i.knowledge_id for i in retrieval.items],
                                                 "items": [i.model_dump(mode="json") for i in retrieval.items],
                                                 "limits_reached": list(retrieval.limits_reached)})
                        await workflow_context.send_message(board)

                    @executor(id="plan", input=ExecutionBoard, output=ExecutionBoard)
                    async def plan(current, workflow_context: WorkflowContext):
                        nonlocal board, stage
                        stage = "planner"
                        request = {**common, "intent": current.intent_assessment.model_dump(mode="json"),
                            "schema": self.schema,
                            "knowledge": {**current.active_knowledge_context.model_dump(mode="json"),
                                "items": knowledge_payload(current.active_knowledge_context.items)}}
                        if current.feedback:
                            request.update({"feedback": current.feedback.model_dump(mode="json"),
                                            "previous_sql": current.sql_candidates[-1].sql,
                                            "previous_plan_requirements": list(plan_requirements)})
                            previous = previous_validation(current)
                            if previous is not None:
                                request["previous_validation"] = previous.model_dump(mode="json")
                        result = await self.planner.run(request)
                        for requirement in result.requirements:
                            if requirement.strip().casefold() not in {r.strip().casefold() for r in plan_requirements}:
                                plan_requirements.append(requirement)
                        board = current.model_copy(update={"plan": result})
                        span.event("plan", {"decision": result.decision, "reason": result.reason,
                                            "requirements": list(result.requirements),
                                            "correction_attempt": current.corrections_used})
                        if result.decision != Decision.PROCEED:
                            board = board.model_copy(update={"stage": result.decision.value.lower(),
                                                             "terminal_message": result.reason})
                        elif current.feedback and any(_canonical_sql(result.sql) == _canonical_sql(old.sql)
                                 for old in current.sql_candidates[prior_candidate_count:]):
                            board = board.model_copy(update={"stage": "failed:no_progress"})
                        else:
                            candidate = Candidate(candidate_id=uuid4(), sql=result.sql, reason=result.reason)
                            board = board.model_copy(update={"stage": "planned",
                                "sql_candidates": current.sql_candidates + (candidate,)})
                        await workflow_context.send_message(board)

                    @executor(id="execute", input=ExecutionBoard, output=ExecutionBoard)
                    async def execute(current, workflow_context: WorkflowContext):
                        nonlocal board, stage
                        stage = "execution"
                        candidate = current.sql_candidates[-1]
                        result_id = uuid4()
                        async with self.recorder.span("sql.execute", parent_span_id=span.span_id,
                                attributes={"candidate_id": str(candidate.candidate_id),
                                            "result_id": str(result_id)}) as sql_span:
                            outcome = await self.executor.execute(SqlRequest(run_id=context.run_id,
                                target=context.target, sql=candidate.sql,
                                timeout_seconds=context.profile.sql_timeout_seconds))
                            sql_span.event("sql_execution", {"candidate_id": str(candidate.candidate_id),
                                "result_id": str(result_id), "status": outcome.status.value})
                        execution = Execution(candidate_id=candidate.candidate_id, result_id=result_id,
                                              outcome=outcome, evidence_span_id=span.span_id)
                        board = current.model_copy(update={"stage": "executed",
                            "execution_outcomes": current.execution_outcomes + (execution,)})
                        stage = "persistence"
                        await save_execution(board, final=True)
                        if current.execution_outcomes:
                            await save_execution(current, final=False)
                        span.event("execution", {"candidate_id": str(candidate.candidate_id),
                            "result_id": str(execution.result_id), "status": outcome.status.value})
                        if outcome.status == ExecutionStatus.SUCCESS and outcome.result and outcome.result.is_complete:
                            board = board.model_copy(update={"stage": "validate" if self.validator else "awaiting_validation"})
                        elif self.validator and _correctable(outcome):
                            feedback = CorrectionFeedback(source="executor", candidate_id=candidate.candidate_id,
                                result_id=execution.result_id, issue=outcome.error.code,
                                evidence=outcome.error.message,
                                instruction="Correct the SQL error using the schema without relaxing safety.")
                            queue_correction(board, feedback)
                        else:
                            infrastructure = (outcome.status == ExecutionStatus.EXECUTION_ERROR
                                and outcome.error is not None
                                and (outcome.error.code.startswith("08")
                                     or outcome.error.code == "connection_error"))
                            board = board.model_copy(update={"stage": (
                                "failed:infrastructure" if infrastructure else "execution_failed")})
                        await workflow_context.send_message(board)

                    @executor(id="validate", input=ExecutionBoard, output=ExecutionBoard)
                    async def validate(current, workflow_context: WorkflowContext):
                        nonlocal board, stage
                        stage = "validator"
                        candidate, execution = current.sql_candidates[-1], current.execution_outcomes[-1]
                        result = execution.outcome.result
                        preview = result.model_dump(mode="json")
                        rows, size = [], 0
                        for row in preview["rows"]:
                            row_size = len(json.dumps(row, ensure_ascii=False).encode("utf-8"))
                            if len(rows) >= 20 or size + row_size > 16_384:
                                break
                            rows.append(row)
                            size += row_size
                        preview["rows"] = rows
                        request = {**common,
                            "intent": current.intent_assessment.model_dump(mode="json"),
                            "planner_requirements": list(plan_requirements),
                            "schema": self.schema,
                            "knowledge": current.active_knowledge_context.model_dump(mode="json"),
                            "sql": candidate.sql, "execution": {
                                "status": execution.outcome.status.value, "result": preview,
                                "rows_included": len(preview["rows"]),
                                "rows_omitted": result.row_count - len(preview["rows"])}}
                        if current.feedback:
                            request["correction_context"] = {
                                "attempt": current.corrections_used,
                                "feedback": current.feedback.model_dump(mode="json"),
                                "previous_validation": (previous_validation(current).model_dump(mode="json")
                                    if previous_validation(current) is not None else None),
                            }
                        assessment = await self.validator.run(request)
                        # Revalidate even custom validator implementations at the selection boundary.
                        assessment = Validation.model_validate(assessment.model_dump(mode="json"))
                        if assessment.verdict == Verdict.ACCEPT:
                            conflicts = _output_type_conflicts(context.original_question, context.interactions, result)
                            if conflicts:
                                details = "; ".join(
                                    f"Output column {name} requires {expected}, but execution returned {actual}"
                                    for name, expected, actual in conflicts)
                                requirements = tuple(SemanticRequirement(
                                    requirement=f"Output column {name} must be of type {expected}",
                                    status="CONTRADICTED", evidence=f"Execution returned {actual}")
                                    for name, expected, actual in conflicts)
                                assessment = Validation(verdict=Verdict.REVISE, reason=details, evidence=details,
                                    correction="Correct the output column types: " + details,
                                    missing_knowledge=(), requirements=assessment.requirements + requirements,
                                    dimension_assessments=assessment.dimension_assessments)
                        if assessment.verdict == Verdict.REVISE and not any(
                            r.status.value in {"UNMET", "CONTRADICTED", "MISSING_EVIDENCE"}
                            for r in assessment.requirements
                        ):
                            raise ValueError("REVISE requires a specific unsupported requirement")
                        if assessment.verdict == Verdict.ACCEPT and not assessment.requirements:
                            raise ValueError("ACCEPT requires semantic requirement assessments")
                        if assessment.verdict in {Verdict.ACCEPT, Verdict.REVISE}:
                            assessed = {r.requirement.strip().casefold() for r in assessment.requirements}
                            if any(r.strip().casefold() not in assessed for r in plan_requirements):
                                raise ValueError("Validator must reassess planner requirements")
                        if (assessment.verdict in {Verdict.ACCEPT, Verdict.REVISE} and current.feedback
                                and previous_validation(current)):
                            prior = previous_validation(current).requirements
                            now = {r.requirement.strip().casefold(): r for r in assessment.requirements}
                            if any(r.requirement.strip().casefold() not in now for r in prior):
                                raise ValueError("Correction must reassess all prior requirements")
                        if assessment.verdict == Verdict.ACCEPT and (
                            len(assessment.dimension_assessments) != len(DIMENSIONS)
                            or {d.dimension for d in assessment.dimension_assessments} != set(DIMENSIONS)
                        ):
                            raise ValueError("ACCEPT requires all validation dimensions")
                        usage = getattr(self.validator, "last_usage", None)
                        record = ValidationRecord(candidate_id=candidate.candidate_id,
                            result_id=execution.result_id, assessment=assessment,
                            invocation_id=usage.invocation_id if usage else None,
                            model_span_id=usage.span_id if usage else None)
                        board = current.model_copy(update={"validation_records": current.validation_records + (record,)})
                        span.event("validation", {"candidate_id": str(candidate.candidate_id),
                            "result_id": str(execution.result_id), "assessment": assessment.model_dump(mode="json"),
                            "invocation_id": str(record.invocation_id) if record.invocation_id else None,
                            "model_span_id": str(record.model_span_id) if record.model_span_id else None})
                        if assessment.verdict == Verdict.ACCEPT:
                            stage = "persistence"
                            await save_execution(board, final=True, selected=True)
                            board = board.model_copy(update={"stage": "validated", "selected_result": execution.result_id})
                        elif assessment.verdict == Verdict.REVISE:
                            feedback = CorrectionFeedback(source="validator", candidate_id=candidate.candidate_id,
                                result_id=execution.result_id, issue=assessment.reason, evidence=assessment.evidence,
                                instruction=assessment.correction, missing_knowledge=assessment.missing_knowledge)
                            queue_correction(board, feedback)
                        elif assessment.verdict == Verdict.CLARIFY:
                            board = board.model_copy(update={"stage": "clarify",
                                                             "terminal_message": assessment.reason})
                        else:
                            board = board.model_copy(update={"stage": "failed:cannot_resolve"})
                        await workflow_context.send_message(board)

                    @executor(id="finish", input=ExecutionBoard, workflow_output=ExecutionBoard)
                    async def finish(current, workflow_context: WorkflowContext):
                        await workflow_context.yield_output(current)

                    workflow = (WorkflowBuilder(start_executor=interpret, max_iterations=30)
                        .add_edge(interpret, retrieve, condition=lambda item: item.stage == "interpreted")
                        .add_edge(interpret, plan, condition=lambda item: item.stage == "retrieved")
                        .add_edge(interpret, finish, condition=lambda item: item.stage not in {"interpreted", "retrieved"})
                        .add_edge(retrieve, plan)
                        .add_edge(plan, execute, condition=lambda item: item.stage == "planned")
                        .add_edge(plan, finish, condition=lambda item: item.stage != "planned")
                        .add_edge(execute, validate, condition=lambda item: item.stage == "validate")
                        .add_edge(execute, plan, condition=lambda item: item.stage == "correct")
                        .add_edge(execute, finish, condition=lambda item: item.stage not in {"validate", "correct"})
                        .add_edge(validate, retrieve, condition=lambda item: item.stage == "correct" and bool(item.feedback.missing_knowledge))
                        .add_edge(validate, plan, condition=lambda item: item.stage == "correct" and not item.feedback.missing_knowledge)
                        .add_edge(validate, finish, condition=lambda item: item.stage != "correct").build())
                    result = await workflow.run(board)
                    outputs = result.get_outputs()
                    if len(outputs) != 1 or not isinstance(outputs[0], ExecutionBoard):
                        raise RuntimeError("Workflow did not produce exactly one board")
                    return outputs[0]
        except Exception:
            # Do not leak provider/database exception text into a run artifact.
            return board.model_copy(update={"stage": f"failed:{stage}"})
