"""Project internal traces onto the owner-authorized evidence surface."""

from app.contracts.models import ErrorInfo

EVENT_FIELDS = {
    "knowledge": {"ids", "items", "queries", "limits_reached"},
    "retrieval": {"knowledge_ids", "items", "queries", "limits_reached"},
    "graph_retrieval": {"selected_ids", "paths", "limits", "context_tokens"},
    "graph_transport": {"calls", "failures", "seconds"},
    "search_error": {"category"},
    "search_attempt": {"attempt", "status", "category"},
    "knowledge_reused": {"knowledge_ids"},
    "execution": {"candidate_id", "result_id", "status"},
    "sql_execution": {"candidate_id", "result_id", "status"},
    "delivery_pending": {"result_id"},
    "correction": {"candidate_id", "result_id", "attempt", "source"},
    "attempt": {"invocation_id", "attempt", "status", "error_code", "finish_reason"},
    "decision": {"action"},
    "decision_validation": {"error_types", "action", "sql_present", "message_present"},
}
ATTRIBUTES = {"target", "knowledge_version", "kind", "model_version", "implementation_version",
              "prompt_id", "prompt_version", "result_id", "candidate_id"}


def public_span(span):
    events = []
    for event in span.events:
        if event.name == "validation":
            assessment = event.payload.get("assessment")
            verdict = assessment.get("verdict") if isinstance(assessment, dict) else None
            if verdict not in {"ACCEPT", "REVISE", "CLARIFY", "CANNOT_RESOLVE"}:
                verdict = None
            payload = {key: event.payload[key] for key in
                       ("candidate_id", "result_id", "invocation_id", "model_span_id")
                       if key in event.payload}
            payload["assessment"] = {"verdict": verdict}
        elif event.name in EVENT_FIELDS:
            payload = {key: value for key, value in event.payload.items()
                       if key in EVENT_FIELDS[event.name]}
        else:
            continue
        events.append(event.model_copy(update={"payload": payload}))
    error = span.error
    if error:
        error = ErrorInfo(code=error.code, stage=error.stage, message="Operation failed")
    return span.model_copy(update={"attributes": {k: v for k, v in span.attributes.items()
                                                  if k in ATTRIBUTES},
                                   "events": tuple(events), "error": error})


def public_usage(usage):
    error = usage.error
    if error:
        error = ErrorInfo(code=error.code, stage=error.stage, message="Operation failed")
    return usage.model_copy(update={"error": error})
