"""One-decision baseline orchestration using shared runtime ports."""

import json
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, ValidationError, model_validator

from app.contracts.models import (
    Action,
    EngineResult,
    ErrorInfo,
    ExecutionStatus,
    ModelRequest,
    ResponseContent,
    ResultRecord,
    RetrievalRequest,
    RunStatus,
    SqlRequest,
)
from app.integrations.llm.prompt import PromptTemplate
from app.knowledge.context import default_count_tokens, knowledge_payload, knowledge_tokens
from app.observability.recorder import EvidenceRecorder
from app.response import compose_result


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["answer", "clarify", "refuse", "unavailable"]
    sql: str | None
    message: str | None

    @model_validator(mode="after")
    def consistent(self):
        if self.action == "answer":
            if not self.sql or not self.sql.strip() or self.message is not None:
                raise ValueError("answer requires SQL only")
        elif self.sql is not None or not self.message or not self.message.strip():
            raise ValueError("clarification or refusal requires a message only")
        return self


class BaselineEngine:
    """Factories bind model and retrieval to the current run's evidence recorder."""

    def __init__(
        self,
        *,
        store,
        model_factory,
        retriever_factory,
        executor,
        schema_by_target,
        prompt_path=None,
    ):
        self.store = store
        self.model_factory = model_factory
        self.retriever_factory = retriever_factory
        self.executor = executor
        self.schema_by_target = dict(schema_by_target)
        path = prompt_path or Path(__file__).resolve().parents[3] / "prompts/baseline/direct.txt"
        self.prompt = PromptTemplate.load("baseline.direct", path)

    async def start(self, context):
        return await self._run(context)

    async def resume(self, context):
        return await self._run(context)

    async def _run(self, context):
        recorder = EvidenceRecorder(self.store, context.run_id)
        try:
            async with recorder.span("baseline", attributes={"target": context.target}) as span:
                schema = self.schema_by_target[context.target]
                if not schema.strip():
                    raise ValueError("empty structural schema")
                retriever = self.retriever_factory(recorder)
                retrieval = await retriever.retrieve(
                    RetrievalRequest(
                        question=context.original_question,
                        history=context.interactions,
                        target=context.target,
                        knowledge_version=context.profile.knowledge_version,
                        needs=(),
                        max_items=10,
                        token_budget=4000,
                    )
                )
                span.event(
                    "knowledge",
                    {
                        "ids": [item.knowledge_id for item in retrieval.items],
                        "items": [item.model_dump(mode="json") for item in retrieval.items],
                        "queries": list(retrieval.queries),
                        "limits_reached": list(retrieval.limits_reached),
                    },
                )
                counter = getattr(retriever, "count_tokens", default_count_tokens)
                if knowledge_tokens(retrieval.items, counter) > 4000:
                    raise ValueError("Knowledge exceeds retrieval budget")
                payload = {
                    "original_question": context.original_question,
                    "clarifications": [i.model_dump(mode="json") for i in context.interactions],
                    "structural_schema": schema,
                    "business_knowledge": knowledge_payload(retrieval.items),
                    "retrieval_limits": list(retrieval.limits_reached),
                }
                request = ModelRequest(
                    run_id=context.run_id,
                    prompt_id=self.prompt.prompt_id,
                    prompt_version=self.prompt.version,
                    content=self.prompt.text
                    + "\n\nINPUT DATA (JSON):\n"
                    + json.dumps(payload, ensure_ascii=False),
                    output_schema=Decision.model_json_schema(),
                )
                response = await self.model_factory(recorder).invoke(request)
                try:
                    decision = Decision.model_validate_json(response.content)
                except ValidationError as exc:
                    try:
                        parsed = json.loads(response.content)
                    except (ValueError, TypeError):
                        parsed = {}
                    if not isinstance(parsed, dict):
                        parsed = {}
                    action = parsed.get("action")
                    span.event("decision_validation", {
                        "error_types": sorted({str(error["type"]) for error in exc.errors(
                            include_input=False, include_context=False, include_url=False)}),
                        "action": action if action in ("answer", "clarify", "refuse", "unavailable") else None,
                        "sql_present": bool(parsed.get("sql")),
                        "message_present": bool(parsed.get("message")),
                    })
                    raise
                span.event("decision", {"action": decision.action})
                if decision.action == "unavailable":
                    return self._failure(
                        context, "insufficient_grounding", "Unable to establish required database grounding", "grounding"
                    )
                if decision.action == "clarify":
                    if len(context.interactions) >= context.profile.max_clarification_turns:
                        return self._failure(
                            context,
                            "clarification_limit",
                            "Clarification limit reached",
                            "decision",
                        )
                    return EngineResult(
                        run_id=context.run_id,
                        status=RunStatus.WAITING,
                        action=Action.CLARIFY,
                        response=ResponseContent(message=decision.message),
                    )
                if decision.action == "refuse":
                    return EngineResult(
                        run_id=context.run_id,
                        status=RunStatus.COMPLETED,
                        action=Action.REFUSE,
                        response=ResponseContent(message=decision.message),
                    )
                candidate_id, result_id = uuid4(), uuid4()
                async with recorder.span("sql.execute", parent_span_id=span.span_id,
                        attributes={"candidate_id": str(candidate_id), "result_id": str(result_id)}) as sql_span:
                    outcome = await self.executor.execute(
                        SqlRequest(
                            run_id=context.run_id,
                            target=context.target,
                            sql=decision.sql,
                            timeout_seconds=context.profile.sql_timeout_seconds,
                        )
                    )
                    sql_span.event("sql_execution", {"candidate_id": str(candidate_id),
                        "result_id": str(result_id), "status": outcome.status.value})
                valid = (
                    outcome.status == ExecutionStatus.SUCCESS
                    and outcome.result is not None
                    and outcome.result.is_complete
                )
                record = ResultRecord(
                    result_id=result_id,
                    run_id=context.run_id,
                    candidate_id=candidate_id,
                    sql=decision.sql,
                    outcome=outcome,
                    is_final_candidate=True,
                    is_selected=valid,
                    is_delivered=False,
                )
                await self.store.save_result(record)
                span.event(
                    "sql_execution",
                    {
                        "candidate_id": str(candidate_id),
                        "result_id": str(result_id),
                        "status": outcome.status.value,
                    },
                )
                if not valid:
                    error = outcome.error or ErrorInfo(
                        code="incomplete_result",
                        message="SQL did not produce a complete result",
                        stage="execute",
                    )
                    return EngineResult(
                        run_id=context.run_id,
                        status=RunStatus.FAILED,
                        outcome_reason="sql_execution_failed",
                        error=error,
                    )
                delivery = compose_result(
                    run_id=context.run_id, candidate_id=candidate_id, result=record
                )
                span.event("delivery_pending", {"result_id": str(result_id)})
                return EngineResult(
                    run_id=context.run_id,
                    status=RunStatus.COMPLETED,
                    action=Action.ANSWER,
                    response=delivery,
                    result_reference=result_id,
                )
        except Exception as exc:
            return self._failure(
                context, type(exc).__name__, "Baseline processing failed", "baseline"
            )

    @staticmethod
    def _failure(context, code, message, stage):
        return EngineResult(
            run_id=context.run_id,
            status=RunStatus.FAILED,
            outcome_reason=code,
            error=ErrorInfo(code=code, message=message, stage=stage),
        )
