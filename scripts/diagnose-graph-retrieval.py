#!/usr/bin/env python3
"""Run one owner-approved synthetic Proposed diagnostic against the existing app."""

import json
import os
import sys
import tempfile
import time
from datetime import datetime
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import UUID

BASE = "http://127.0.0.1:18710/api/runs"
QUESTION = "How many distinct accounts have an insurance standing order? Count recorded orders, not payments."
OPERATIONS = {"graph_retrieval", "retrieval", "model.invoke", "proposed.workflow", "search.transport"}
ERRORS = {"TimeoutError", "SearchTransportError", "ModelCallError", "operation_failed",
          "timeout", "connection", "rate_limit", "provider_unavailable", "provider_error",
          "authentication", "invalid_response", "cancelled"}


def request(url, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    with urlopen(Request(url, data=data, headers={"Content-Type": "application/json"}), timeout=15) as response:
        return json.load(response)


def duration(span):
    try:
        start = datetime.fromisoformat(span["started_at"].replace("Z", "+00:00"))
        end = datetime.fromisoformat(span["ended_at"].replace("Z", "+00:00"))
        seconds = (end - start).total_seconds()
        return round(seconds, 3) if seconds >= 0 else None
    except (KeyError, TypeError, ValueError):
        return None


def code(error):
    value = error.get("code") if isinstance(error, dict) else None
    return value if value in ERRORS else "other_or_unavailable" if value else None


def summarize(run, evidence):
    spans = evidence.get("spans", [])
    output = []
    for span in spans:
        if span.get("operation") not in OPERATIONS:
            continue
        entry = {"operation": span["operation"], "status": span.get("status"),
                 "seconds": duration(span), "error_code": code(span.get("error"))}
        if span["operation"] == "model.invoke":
            kind = span.get("attributes", {}).get("kind")
            entry["kind"] = kind if kind in ("embedding", "chat") else "unknown"
            entry["parent_is_retrieval"] = any(
                parent.get("span_id") == span.get("parent_span_id") and parent.get("operation") == "retrieval"
                for parent in spans)
        if span["operation"] == "graph_retrieval":
            entry["graph_transport"] = [
                {key: event.get("payload", {}).get(key) for key in ("calls", "failures", "seconds")}
                for event in span.get("events", []) if event.get("name") == "graph_transport"]
        if span["operation"] == "search.transport":
            entry["error_categories"] = [event.get("payload", {}).get("category")
                                         for event in span.get("events", [])
                                         if event.get("name") == "search_error"]
        output.append(entry)
    usage = evidence.get("usage_summary") or {}
    model_kinds = {s.get("span_id"): s.get("attributes", {}).get("kind") for s in spans
                   if s.get("operation") == "model.invoke"}
    attempt_rows = [{"kind": model_kinds.get(u.get("span_id"))
                     if model_kinds.get(u.get("span_id")) in ("embedding", "chat") else "unknown",
                     "status": u.get("status") if u.get("status") in ("success", "error") else "unknown",
                     "duration_ms": u.get("duration_ms"), "error_code": code(u.get("error"))}
                    for u in evidence.get("usage", [])]
    profile = evidence.get("profile") or {}
    runtime = profile.get("runtime") or {}
    return {"run_id": run["run_id"], "status": run.get("status"), "run_error_code": code(run.get("error")),
            "profile": profile.get("name"), "source_sha256": runtime.get("source_sha256"),
            "search_index": runtime.get("search_index"), "graph_mode": runtime.get("graph_mode"),
            "processing_timeout_seconds": profile.get("processing_timeout_seconds"),
            "durations": evidence.get("durations"),
            "counts": {key: usage.get(key) for key in ("chat_invocations", "chat_attempts",
                "embedding_invocations", "embedding_attempts", "failed_attempts", "retries", "incomplete_invocations")},
            "spans": output, "model_attempts": attempt_rows,
            "limitations": ["Older revisions may not record Search transport or graph operation timings.",
                "Graph timing covers graph adapter operations, including local overhead, not provider-only latency.",
                "Retrieval spans include embedding, Search transport, and local/evidence overhead; nested spans overlap.",
                "Missing or cancelled spans do not establish provider completion."]}


def main():
    print("One Proposed run using the evaluation profile may incur paid inference costs.", flush=True)
    if input("Type RUN ONE to authorize exactly one synthetic run: ").strip() != "RUN ONE":
        print("Cancelled; no request sent.")
        return 1
    try:
        run = request(BASE, {"engine": "proposed", "target": "financial", "profile": "evaluation", "question": QUESTION})
        run_id = str(UUID(run["run_id"]))
        print(f"Run submitted: {run_id}", file=sys.stderr, flush=True)
        deadline = time.monotonic() + 120
        while run.get("status") not in ("COMPLETED", "FAILED", "WAITING"):
            if time.monotonic() >= deadline:
                raise TimeoutError
            time.sleep(1)
            run = request(f"{BASE}/{run_id}")
        evidence = request(f"{BASE}/{run_id}/evidence")
        report = json.dumps(summarize(run, evidence), indent=2)
        fd, path = tempfile.mkstemp(prefix="graph-diagnostic-", suffix=".json", dir="/tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as output:
            output.write(report + "\n")
        print(report)
        print(f"Sanitized report saved to {path}", file=sys.stderr)
        return 0
    except (HTTPError, URLError, TimeoutError, OSError, KeyError, ValueError, TypeError):
        print("Diagnostic request failed or timed out. A submitted run may still be active; do not rerun automatically.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
