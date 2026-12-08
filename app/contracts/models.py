"""Versioned data contracts shared by application components."""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator


class Contract(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class RunStatus(StrEnum):
    QUEUED = "QUEUED"
    PROCESSING = "PROCESSING"
    WAITING = "WAITING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class Action(StrEnum):
    ANSWER = "ANSWER"
    CLARIFY = "CLARIFY"
    REFUSE = "REFUSE"


class RuntimeConfiguration(Contract):
    source_sha256: str
    schema_sha256: str
    search_mode: str
    graph_mode: str
    gremlin_client_version: str | None = None
    gremlin_factory: str | None = None
    search_index: str | None = None
    search_api_version: str | None = None
    chat_deployment: str
    embedding_deployment: str | None = None
    model_max_attempts: int
    model_timeout_seconds: float
    search: dict[str, JsonValue] = Field(default_factory=dict)
    graph: dict[str, JsonValue] = Field(default_factory=dict)
    sql: dict[str, JsonValue] = Field(default_factory=dict)
    retrieval: dict[str, JsonValue] = Field(default_factory=dict)


class ExecutionProfile(Contract):
    name: str
    version: str
    model: str
    max_clarification_turns: int = Field(ge=0)
    max_correction_attempts: int = Field(ge=0)
    sql_timeout_seconds: float = Field(gt=0)
    processing_timeout_seconds: float = Field(gt=0)
    knowledge_version: str
    data_version: str
    prompt_version: str
    runtime: RuntimeConfiguration | None = None


class Interaction(Contract):
    clarification: str
    reply: str


class RunContext(Contract):
    run_id: UUID
    owner_id: str
    engine: str
    target: str
    original_question: str
    interactions: tuple[Interaction, ...] = ()
    profile: ExecutionProfile
    # JSON text prevents nested mutation and remains opaque to the shared layer.
    engine_state_json: str = "{}"

    @model_validator(mode="after")
    def validate_state(self):
        import json

        if not isinstance(json.loads(self.engine_state_json), dict):
            raise ValueError("engine state must be a JSON object")
        return self


class ErrorInfo(Contract):
    code: str
    message: str
    stage: str


class ResponseContent(Contract):
    message: str
    delivered_result_id: UUID | None = None


class EngineResult(Contract):
    run_id: UUID
    status: RunStatus
    action: Action | None = None
    outcome_reason: str | None = None
    response: ResponseContent | None = None
    result_reference: UUID | None = None
    error: ErrorInfo | None = None


class Column(Contract):
    name: str
    database_type: str
    nullable: bool | None = None


class QueryResult(Contract):
    columns: tuple[Column, ...]
    # Each cell is an explicitly tagged value produced by typed_values.encode_value.
    rows: tuple[tuple[dict[str, JsonValue], ...], ...]
    row_count: int = Field(ge=0)
    is_complete: bool

    @model_validator(mode="after")
    def validate_shape(self):
        from app.contracts.typed_values import decode_value

        if any(len(row) != len(self.columns) for row in self.rows):
            raise ValueError("row width differs from column metadata")
        if self.row_count != len(self.rows):
            raise ValueError("row_count must count the rows present")
        for row in self.rows:
            for cell in row:
                decode_value(cell)
        return self


class ExecutionStatus(StrEnum):
    SUCCESS = "SUCCESS"
    SAFETY_REJECTED = "SAFETY_REJECTED"
    EXECUTION_ERROR = "EXECUTION_ERROR"
    TIMEOUT = "TIMEOUT"
    RESOURCE_LIMIT = "RESOURCE_LIMIT"


class SqlRequest(Contract):
    run_id: UUID
    target: str
    sql: str
    timeout_seconds: float = Field(gt=0)


class SqlOutcome(Contract):
    status: ExecutionStatus
    result: QueryResult | None = None
    error: ErrorInfo | None = None


class Usage(Contract):
    invocation_id: UUID
    run_id: UUID
    span_id: UUID
    model: str
    deployment: str
    status: str
    request_id: str | None = None
    embedding_input_items: int | None = Field(default=None, ge=0)
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    cached_tokens: int | None = Field(default=None, ge=0)
    other_tokens: dict[str, int] = Field(default_factory=dict)
    duration_ms: float | None = Field(default=None, ge=0)
    estimated_cost: Decimal | None = None
    pricing_version: str | None = None
    error: ErrorInfo | None = None


class ModelRequest(Contract):
    run_id: UUID
    prompt_id: str
    prompt_version: str
    content: str
    output_schema: dict[str, JsonValue] | None = None


class ModelResponse(Contract):
    content: str
    usage: Usage


class EmbeddingRequest(Contract):
    run_id: UUID
    texts: tuple[str, ...]
    model_version: str


class EmbeddingResponse(Contract):
    vectors: tuple[tuple[float, ...], ...]
    usage: Usage


class RetrievalRequest(Contract):
    question: str
    history: tuple[Interaction, ...]
    target: str
    knowledge_version: str
    needs: tuple[str, ...]
    max_items: int = Field(gt=0)
    token_budget: int = Field(gt=0)


class Relationship(Contract):
    source_id: str
    relation: str
    target_id: str


class KnowledgeItem(Contract):
    knowledge_id: str
    content: str
    rank: int = Field(gt=0)
    provenance: str
    relationships: tuple[Relationship, ...] = ()
    score: float | None = None


class RetrievalResult(Contract):
    items: tuple[KnowledgeItem, ...]
    queries: tuple[str, ...] = ()
    limits_reached: tuple[str, ...] = ()


class TraceEvent(Contract):
    name: str
    occurred_at: datetime
    payload: dict[str, JsonValue] = Field(default_factory=dict)


class TraceSpan(Contract):
    span_id: UUID
    run_id: UUID
    parent_span_id: UUID | None = None
    operation: str
    component: str
    status: str
    started_at: datetime
    ended_at: datetime | None = None
    attributes: dict[str, JsonValue] = Field(default_factory=dict)
    events: tuple[TraceEvent, ...] = ()
    error: ErrorInfo | None = None


class RunRecord(Contract):
    context: RunContext
    status: RunStatus
    initial_action: Action | None = None
    terminal_action: Action | None = None
    outcome_reason: str | None = None
    created_at: datetime
    completed_at: datetime | None = None


class MessageRecord(Contract):
    message_id: UUID
    run_id: UUID
    role: str
    content: str
    created_at: datetime
    action: Action | None = None


class ResultRecord(Contract):
    result_id: UUID
    run_id: UUID
    candidate_id: UUID
    sql: str
    outcome: SqlOutcome
    is_final_candidate: bool
    is_selected: bool
    is_delivered: bool


class StartRequest(Contract):
    engine: str
    target: str
    question: str
    profile: str


class ResumeRequest(Contract):
    reply: str


class RunView(Contract):
    run_id: UUID
    owner_id: str
    status: RunStatus
    initial_action: Action | None = None
    terminal_action: Action | None = None
    outcome_reason: str | None = None
    response: ResponseContent | None = None
    error: ErrorInfo | None = None


class UsageSummary(Contract):
    chat_invocations: int
    chat_attempts: int
    embedding_invocations: int
    embedding_attempts: int
    failed_attempts: int
    retries: int
    unknown_kind_attempts: int
    unknown_kind_invocations: int
    unknown_status_attempts: int
    incomplete_invocations: int
    embedding_attempted_items: int | None
    embedding_successful_items: int | None
    input_tokens: int | None
    output_tokens: int | None
    cached_tokens: int | None
    known_input_tokens: int
    known_output_tokens: int
    known_cached_tokens: int
    known_embedding_attempted_items: int
    unknown_cost_attempts: int
    unknown_input_token_attempts: int
    unknown_output_token_attempts: int
    unknown_cached_token_attempts: int
    unknown_embedding_item_attempts: int
    estimated_cost: Decimal | None
    pricing_versions: tuple[str, ...]


class DurationSummary(Contract):
    processing_seconds: float | None = None
    clarification_wait_seconds: float | None = None
    queue_wait_seconds: float | None = None
    complete: bool = False


class EvidenceView(Contract):
    run_id: UUID
    owner_id: str
    spans: tuple[TraceSpan, ...]
    usage: tuple[Usage, ...]
    usage_summary: UsageSummary | None = None
    durations: DurationSummary | None = None
    engine: str | None = None
    target: str | None = None
    profile: ExecutionProfile | None = None
    elapsed_seconds: float | None = None
    selected_candidate_id: UUID | None = None
    selected_result_id: UUID | None = None
    selected_sql: str | None = None
    delivered_result_id: UUID | None = None
    candidates: tuple["CandidateEvidence", ...] = ()


class CandidateEvidence(Contract):
    candidate_id: UUID
    result_id: UUID
    sql: str
    status: ExecutionStatus
    error: ErrorInfo | None = None
    is_final_candidate: bool
    is_selected: bool
    is_delivered: bool


class ResultView(Contract):
    run_id: UUID
    owner_id: str
    result_id: UUID
    result: QueryResult
