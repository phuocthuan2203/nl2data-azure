"""Typed, run-local artifacts for the Proposed execution slice."""

from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.contracts.models import Interaction, RetrievalResult, SqlOutcome


class Artifact(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Decision(StrEnum):
    PROCEED = "PROCEED"
    CLARIFY = "CLARIFY"
    REFUSE = "REFUSE"


class IntentAssessment(Artifact):
    decision: Decision
    intent: str = Field(min_length=1)
    knowledge_needs: tuple[str, ...]
    reason: str = Field(min_length=1)


class Plan(Artifact):
    decision: Decision
    sql: str | None
    reason: str = Field(min_length=1)

    @model_validator(mode="after")
    def check_sql(self):
        if (self.decision == Decision.PROCEED) != bool(self.sql and self.sql.strip()):
            raise ValueError("SQL is required only for a proceeding plan")
        return self


class Candidate(Artifact):
    candidate_id: UUID
    sql: str
    reason: str


class Execution(Artifact):
    candidate_id: UUID
    result_id: UUID
    outcome: SqlOutcome
    evidence_span_id: UUID | None = None


class Verdict(StrEnum):
    ACCEPT = "ACCEPT"
    REVISE = "REVISE"
    CLARIFY = "CLARIFY"
    CANNOT_RESOLVE = "CANNOT_RESOLVE"


class Validation(Artifact):
    verdict: Verdict
    reason: str = Field(min_length=1)
    evidence: str = Field(min_length=1)
    correction: str | None
    missing_knowledge: tuple[str, ...]

    @model_validator(mode="after")
    def check_feedback(self):
        if self.verdict == Verdict.REVISE and not (self.correction and self.correction.strip()):
            raise ValueError("REVISE requires actionable correction")
        return self


class ValidationRecord(Artifact):
    candidate_id: UUID
    result_id: UUID
    assessment: Validation
    invocation_id: UUID | None = None
    model_span_id: UUID | None = None


class CorrectionFeedback(Artifact):
    source: str
    candidate_id: UUID
    result_id: UUID
    issue: str
    evidence: str
    instruction: str
    missing_knowledge: tuple[str, ...] = ()


class ExecutionBoard(Artifact):
    run_id: UUID
    original_question: str
    interactions: tuple[Interaction, ...] = ()
    stage: str = "created"
    terminal_message: str | None = None
    intent_assessment: IntentAssessment | None = None
    retrieved_knowledge: tuple[RetrievalResult, ...] = ()
    active_knowledge_context: RetrievalResult | None = None
    plan: Plan | None = None
    sql_candidates: tuple[Candidate, ...] = ()
    execution_outcomes: tuple[Execution, ...] = ()
    validation_records: tuple[ValidationRecord, ...] = ()
    corrections_used: int = 0
    feedback: CorrectionFeedback | None = None
    evidence_span_ids: tuple[UUID, ...] = ()
    selected_result: UUID | None = None
