"""Deterministic MAF workflow for the unvalidated Proposed execution slice."""

import asyncio
from uuid import uuid4

from agent_framework import WorkflowBuilder, WorkflowContext, executor

from app.contracts.models import (
    ExecutionStatus, ResultRecord, RetrievalRequest, SqlRequest,
)

from .models import Candidate, Decision, Execution, ExecutionBoard


class ProposedOrchestrator:
    def __init__(self, interpreter, planner, retriever, executor, recorder, persistence,
                 schema, *, max_items=20, token_budget=4000):
        self.interpreter, self.planner, self.retriever = interpreter, planner, retriever
        self.executor, self.recorder, self.persistence = executor, recorder, persistence
        self.schema, self.max_items, self.token_budget = schema, max_items, token_budget

    async def run(self, context):
        if self.recorder.run_id != context.run_id:
            raise ValueError("recorder belongs to another run")
        board = ExecutionBoard(run_id=context.run_id, original_question=context.original_question,
                               interactions=context.interactions)
        stage = "interpreter"
        common = {"question": context.original_question,
                  "history": [i.model_dump(mode="json") for i in context.interactions]}
        try:
            async with asyncio.timeout(context.profile.processing_timeout_seconds):
                async with self.recorder.span("proposed.workflow", attributes={
                    "target": context.target, "knowledge_version": context.profile.knowledge_version
                }) as span:
                    board = board.model_copy(update={"evidence_span_ids": (span.span_id,)})

                    @executor(id="interpret", input=ExecutionBoard, output=ExecutionBoard)
                    async def interpret(current, workflow_context: WorkflowContext):
                        nonlocal board, stage
                        stage = "interpreter"
                        intent = await self.interpreter.run(common)
                        board = current.model_copy(update={"stage": "interpreted",
                                                           "intent_assessment": intent})
                        span.event("interpretation", {"assessment": intent.model_dump(mode="json")})
                        if intent.decision != Decision.PROCEED:
                            board = board.model_copy(update={"stage": intent.decision.value.lower()})
                        await workflow_context.send_message(board)

                    @executor(id="retrieve", input=ExecutionBoard, output=ExecutionBoard)
                    async def retrieve(current, workflow_context: WorkflowContext):
                        nonlocal board, stage
                        stage = "retrieval"
                        retrieval = await self.retriever.retrieve(RetrievalRequest(
                            question=context.original_question, history=context.interactions,
                            target=context.target, knowledge_version=context.profile.knowledge_version,
                            needs=current.intent_assessment.knowledge_needs, max_items=self.max_items,
                            token_budget=self.token_budget))
                        board = current.model_copy(update={"stage": "retrieved",
                            "retrieved_knowledge": (retrieval,), "active_knowledge_context": retrieval})
                        span.event("retrieval", {"knowledge_ids": [i.knowledge_id for i in retrieval.items],
                                                 "limits_reached": list(retrieval.limits_reached)})
                        await workflow_context.send_message(board)

                    @executor(id="plan", input=ExecutionBoard, output=ExecutionBoard)
                    async def plan(current, workflow_context: WorkflowContext):
                        nonlocal board, stage
                        stage = "planner"
                        result = await self.planner.run({**common,
                            "intent": current.intent_assessment.model_dump(mode="json"),
                            "schema": self.schema,
                            "knowledge": current.active_knowledge_context.model_dump(mode="json")})
                        board = current.model_copy(update={"plan": result})
                        span.event("plan", {"decision": result.decision, "reason": result.reason})
                        if result.decision != Decision.PROCEED:
                            board = board.model_copy(update={"stage": result.decision.value.lower()})
                        else:
                            candidate = Candidate(candidate_id=uuid4(), sql=result.sql, reason=result.reason)
                            board = board.model_copy(update={"stage": "planned", "sql_candidates": (candidate,)})
                        await workflow_context.send_message(board)

                    @executor(id="execute", input=ExecutionBoard, output=ExecutionBoard)
                    async def execute(current, workflow_context: WorkflowContext):
                        nonlocal board, stage
                        stage = "execution"
                        candidate = current.sql_candidates[-1]
                        outcome = await self.executor.execute(SqlRequest(run_id=context.run_id,
                            target=context.target, sql=candidate.sql,
                            timeout_seconds=context.profile.sql_timeout_seconds))
                        execution = Execution(candidate_id=candidate.candidate_id, result_id=uuid4(),
                                              outcome=outcome)
                        board = current.model_copy(update={"stage": "executed", "execution_outcomes": (execution,)})
                        stage = "persistence"
                        await self.persistence.save_result(ResultRecord(result_id=execution.result_id,
                            run_id=context.run_id, candidate_id=candidate.candidate_id, sql=candidate.sql,
                            outcome=outcome, is_final_candidate=True, is_selected=False, is_delivered=False),
                            span_id=span.span_id)
                        span.event("execution", {"candidate_id": str(candidate.candidate_id),
                            "result_id": str(execution.result_id), "status": outcome.status.value})
                        status = "awaiting_validation" if (outcome.status == ExecutionStatus.SUCCESS
                            and outcome.result is not None and outcome.result.is_complete) else "execution_failed"
                        board = board.model_copy(update={"stage": status})
                        await workflow_context.send_message(board)

                    @executor(id="finish", input=ExecutionBoard, workflow_output=ExecutionBoard)
                    async def finish(current, workflow_context: WorkflowContext):
                        await workflow_context.yield_output(current)

                    workflow = (WorkflowBuilder(start_executor=interpret)
                        .add_edge(interpret, retrieve, condition=lambda item: item.stage == "interpreted")
                        .add_edge(interpret, finish, condition=lambda item: item.stage != "interpreted")
                        .add_edge(retrieve, plan)
                        .add_edge(plan, execute, condition=lambda item: item.stage == "planned")
                        .add_edge(plan, finish, condition=lambda item: item.stage != "planned")
                        .add_edge(execute, finish).build())
                    result = await workflow.run(board)
                    outputs = result.get_outputs()
                    if len(outputs) != 1 or not isinstance(outputs[0], ExecutionBoard):
                        raise RuntimeError("Workflow did not produce exactly one board")
                    return outputs[0]
        except Exception:
            # Do not leak provider/database exception text into a run artifact.
            return board.model_copy(update={"stage": f"failed:{stage}"})
