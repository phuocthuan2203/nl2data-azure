"""Run Manager adapter for the Proposed agent workflow."""

import json

from app.contracts.models import Action, EngineResult, ErrorInfo, ExecutionProfile, ResponseContent, RunStatus
from app.observability.recorder import EvidenceRecorder
from app.response import compose_result

from .agents import make_agents, make_validator
from .models import ExecutionBoard, Verdict
from .orchestrator import ProposedOrchestrator


class ProposedEngine:
    """Bind independent agents, retrieval and evidence to the current run."""

    def __init__(self, *, store, model_factory, retriever_factory, executor, schema_by_target,
                 agent_factory=None):
        self.store, self.model_factory = store, model_factory
        self.retriever_factory, self.executor = retriever_factory, executor
        self.schema_by_target = dict(schema_by_target)
        self.agent_factory = agent_factory

    async def start(self, context):
        return await self._run(context, resume=False)

    async def resume(self, context):
        return await self._run(context, resume=True)

    async def _previous_board(self, context):
        state = json.loads(context.engine_state_json)
        if (state.get("version") != 1 or state.get("target") != context.target
                or state.get("owner_id") != context.owner_id
                or ExecutionProfile.model_validate(state.get("profile")) != context.profile):
            raise ValueError("Invalid Proposed continuation state")
        board = ExecutionBoard.model_validate(state["board"])
        if (board.run_id != context.run_id or board.original_question != context.original_question
                or board.stage != "clarify"
                or len(context.interactions) != len(board.interactions) + 1
                or context.interactions[:-1] != board.interactions):
            raise ValueError("Continuation does not match the original run")
        executions = []
        for execution in board.execution_outcomes:
            result = await self.store.get_result(context.owner_id, context.run_id, execution.result_id)
            if result is None or result.candidate_id != execution.candidate_id:
                raise ValueError("Continuation result is unavailable")
            executions.append(execution.model_copy(update={"outcome": result.outcome}))
        return board.model_copy(update={"execution_outcomes": tuple(executions)})

    async def _run(self, context, *, resume):
        try:
            previous = await self._previous_board(context) if resume else None
            if not resume and (context.interactions or json.loads(context.engine_state_json)):
                raise ValueError("Start requires an initial run")
            schema = self.schema_by_target[context.target]
            if not schema.strip():
                raise ValueError("Empty structural schema")
            recorder = EvidenceRecorder(self.store, context.run_id)
            if self.agent_factory:
                interpreter, planner, validator = self.agent_factory(recorder)
            else:
                model = self.model_factory(recorder)
                interpreter, planner = make_agents(model, context.run_id)
                validator = make_validator(model, context.run_id)
            if validator is None:
                raise ValueError("Independent Validator is required")
            board = await ProposedOrchestrator(interpreter, planner,
                self.retriever_factory(recorder), self.executor, recorder, self.store, schema,
                validator=validator).run(context, previous_board=previous)
            state_board = board.model_dump(mode="json")
            for execution in state_board["execution_outcomes"]:
                # The durable ResultRecord owns the potentially large typed payload.
                execution["outcome"]["result"] = None
            await self.store.save_engine_state(context.run_id, {
                "version": 1, "owner_id": context.owner_id, "target": context.target,
                "profile": context.profile.model_dump(mode="json"),
                "board": state_board,
            })
            if board.stage == "validated":
                validation = board.validation_records[-1]
                execution = board.execution_outcomes[-1]
                if (validation.assessment.verdict != Verdict.ACCEPT
                        or validation.result_id != board.selected_result
                        or execution.result_id != board.selected_result
                        or validation.candidate_id != execution.candidate_id):
                    raise ValueError("Selected result lacks matching validation")
                record = await self.store.get_result(context.owner_id, context.run_id,
                                                     board.selected_result)
                response = compose_result(run_id=context.run_id,
                                          candidate_id=execution.candidate_id, result=record)
                return EngineResult(run_id=context.run_id, status=RunStatus.COMPLETED,
                    action=Action.ANSWER, response=response, result_reference=board.selected_result)
            if board.stage == "clarify":
                if len(context.interactions) >= context.profile.max_clarification_turns:
                    return EngineResult(run_id=context.run_id, status=RunStatus.COMPLETED,
                        action=Action.REFUSE, outcome_reason="clarification_limit",
                        response=ResponseContent(message="Further clarification is required, but the limit has been reached."))
                if not board.terminal_message or not board.terminal_message.strip():
                    raise ValueError("Clarification has no question")
                return EngineResult(run_id=context.run_id, status=RunStatus.WAITING,
                    action=Action.CLARIFY, response=ResponseContent(message=board.terminal_message))
            if board.stage == "refuse":
                if not board.terminal_message or not board.terminal_message.strip():
                    raise ValueError("Refusal has no reason")
                return EngineResult(run_id=context.run_id, status=RunStatus.COMPLETED,
                    action=Action.REFUSE, response=ResponseContent(message=board.terminal_message))
            reason = board.stage.replace(":", "_")
            return self._failure(context, reason)
        except Exception as exc:
            return self._failure(context, type(exc).__name__)

    @staticmethod
    def _failure(context, reason):
        return EngineResult(run_id=context.run_id, status=RunStatus.FAILED,
            outcome_reason=reason, error=ErrorInfo(code=reason,
            message="Proposed processing failed", stage="proposed"))
