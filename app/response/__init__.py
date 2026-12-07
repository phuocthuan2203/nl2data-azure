"""Engine-independent delivery of selected, complete query results."""

from uuid import UUID

from app.contracts.models import ExecutionStatus, ResponseContent, ResultRecord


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
    return ResponseContent(
        message=f"Query completed. {query.row_count} row(s) returned.",
        delivered_result_id=result.result_id,
    )
