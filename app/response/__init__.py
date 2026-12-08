"""Engine-independent delivery of selected, complete query results."""

from uuid import UUID
import json

from app.contracts.models import ExecutionStatus, ResponseContent, ResultRecord
from app.contracts.typed_values import decode_value


def compose_result(*, run_id: UUID, candidate_id: UUID, result: ResultRecord) -> ResponseContent:
    """Compose a response only for the explicitly selected, authorized candidate.

    The caller must establish the engine-specific authorization to select a candidate;
    this function verifies identity and completeness, without semantic validation.
    The full typed result remains available through delivered_result_id.
    """
    if (
        result.run_id != run_id
        or result.candidate_id != candidate_id
        or not result.is_final_candidate
        or not result.is_selected
        or result.outcome.status != ExecutionStatus.SUCCESS
        or result.outcome.result is None
        or not result.outcome.result.is_complete
    ):
        raise ValueError("Result is not eligible for delivery")
    query = result.outcome.result
    preview = [[decode_value(cell) for cell in row] for row in query.rows[:10]]
    payload = {"columns": [column.name for column in query.columns], "rows": preview}
    rendered = json.dumps(payload, ensure_ascii=False, default=str)
    if len(rendered) > 4000:
        rendered = "Preview omitted; retrieve the full result using the result reference."
    elif query.row_count > len(preview):
        rendered += " (preview; retrieve the full result using the result reference)"
    return ResponseContent(
        message=f"Query completed. {query.row_count} row(s) returned. {rendered}",
        delivered_result_id=result.result_id,
    )
