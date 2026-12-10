"""Loopback-only synthetic API for the Chrome result-table test."""

import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

WEB = Path(__file__).resolve().parents[3] / "app" / "web"
history_count = 12
history_deleted = set()
delete_failure = None


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        global history_count, delete_failure
        if self.path.startswith("/test/history?"):
            history_count = int(parse_qs(urlsplit(self.path).query).get("count", [12])[0])
            history_deleted.clear()
            delete_failure = None
            self.send_response(204)
            self.end_headers()
            return
        if self.path.startswith("/test/delete-failure?"):
            delete_failure = parse_qs(urlsplit(self.path).query).get("id", [None])[0]
            self.send_response(204)
            self.end_headers()
            return
        path = self.path.split("?", 1)[0]
        if path == "/product/user":
            data = (WEB / "templates/product/user.html").read_bytes()
            mime = "text/html"
        elif path in {"/product-assets/wireframe-common.js", "/product-assets/user-wireframe.js",
                      "/product-assets/evidence-template.html"}:
            data = (WEB / "static/product" / path.rsplit("/", 1)[-1]).read_bytes()
            mime = "text/html" if path.endswith(".html") else "text/javascript"
        else:
            if path == "/api/me":
                payload = {"role": "USER", "status": "ACTIVE", "credits": 3}
            elif path == "/api/runs/engines":
                payload = {"engines": ["Baseline", "Proposed"], "profiles": ["interactive"]}
            elif path == "/api/runs":
                offset = int(parse_qs(urlsplit(self.path).query).get("offset", [0])[0])
                remaining = [i for i in range(history_count) if i not in history_deleted]
                payload = {"items": [
                    {"run_id": str(i), "engine": "Baseline", "question": f"Session {i} with a long question that wraps on narrow screens", "status": "PROCESSING" if i == 2 else "WAITING" if i == 4 else "COMPLETED"}
                    for i in remaining[offset:offset + 20]
                ], "next_offset": offset + 20 if offset + 20 < len(remaining) else None}
            elif path in {"/api/runs/Baseline/evidence", "/api/runs/Proposed/evidence"}:
                payload = {"timeline": [
                    {"id": str(i), "parent_id": "0" if i == 2 else None, "sequence": i + 1, "started_at": f"2026-12-10T00:00:{i:02d}Z", "component": "Proposed workflow" if i == 0 else "Interpreter" if i == 1 else "SQL execution" if i == 2 else "Graph retrieval", "responsibility": "Recorded responsibility", "status": "success", "duration_ms": 16.781000000000002 if i == 1 else 0.10369205847382545 if i == 2 else 1200, "events": [{"kind": "graph_retrieval", "data": {"selected_ids": ["K012"], "relations": ["DEPENDS_ON"], "recorded_path_count": 1, "queries": ["count customers"], "selected_items": [{"id": "K012", "title": "Customer count", "statement": "Count customers.", "source": "Release", "source_version": "v1", "score": 0.005}], "knowledge_edges": [{"source_id": "K012", "target_id": "K013", "relation": "DEPENDS_ON"}], "input_fields": ["question", "schema"], "input_knowledge_ids": ["K012"]}}]} for i in range(18 if "Proposed" in path else 4)], "spans": [], "usage": [{"model": "test-model", "status": "success",
                           "input_tokens": 10, "output_tokens": None, "duration_ms": 1200,
                           "invocation_id": "example", "span_id": "1", "purpose": "Interpret the question", "kind": "chat", "estimated_cost": "0.00000003"}], "candidates": []}
                if "Proposed" in path:
                    payload["outcome_summary"] = {"category": "FAILED", "component": "SQL execution", "reason": "Recorded failure", "span_id": "12", "supporting_evidence": [{"span_id": "12", "kind": "graph_retrieval", "data": {}, "disposition": "terminal"}]}
                payload["timeline"][1]["events"][0]["data"].update({
                    "retrieved_ids": ["K010", "K011", "K012"],
                    "items": [{"id": "K010", "statement": "Recorded statement", "rank": 1, "score": 0.123456789}],
                })
                payload["timeline"][1].update({
                    "operation": "product.model_summary",
                    "input_summary": {"question": "How many accounts?", "intent": "count accounts",
                                      "knowledge_needs": ["account count"], "knowledge_ids": ["K012"],
                                      "fields": ["question", "schema"], "sql": "SELECT count(*)",
                                      "execution_status": "SUCCESS"},
                    "output_summary": {"decision": "ACCEPT", "intent": "count accounts",
                                       "knowledge_needs": ["account count"], "sql": "SELECT count(*)",
                                       "requirement_count": 1,
                                       "requirement_status_counts": {"SUPPORTED": 1}},
                })
                payload["timeline"][3].update({"operation": "product.model_summary",
                                               "input_summary": None, "output_summary": None})
            elif path in {"/api/runs/Baseline/usage", "/api/runs/Proposed/usage"}:
                payload = {"usage": {}, "cost": {"known_subtotal_usd": 0.00000003,
                           "currency": "USD", "completeness": "complete"},
                           "durations": {}, "attempts": [{"invocation_id": "example",
                           "cost": {"known_subtotal_usd": 0.00000003,
                                    "completeness": "complete"}}]}
            elif path in {"/api/runs/Baseline/result", "/api/runs/Proposed/result"}:
                payload = {"result": {
                    "columns": [{"name": "District"}, {"name": "Value"}],
                    "rows": [[{"value": f"District {i}"}, {"value": f"value {i}"}]
                             for i in range(40)],
                    "row_count": 40,
                    "is_complete": True,
                }}
            elif path.startswith("/api/runs/") and path.rsplit("/", 1)[-1].isdigit():
                run_id = int(path.rsplit("/", 1)[-1])
                if run_id in history_deleted:
                    self.send_error(404)
                    return
                payload = {"status": "PROCESSING" if run_id == 2 else "COMPLETED", "terminal_action": "ANSWER", "response": {"message": "Recorded answer"}}
            elif path in {"/api/runs/Baseline", "/api/runs/Proposed"}:
                payload = {"status": "COMPLETED", "terminal_action": "ANSWER", "response": {
                    "message": "Answer", "delivered_result_id": "result"
                }}
            else:
                self.send_error(404)
                return
            data = json.dumps(payload).encode()
            mime = "application/json"
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.end_headers()
        self.wfile.write(data)

    def do_DELETE(self):
        identifier = self.path.rsplit("/", 1)[-1]
        if not identifier.isdigit():
            self.send_error(404)
            return
        if identifier == delete_failure:
            self.send_error(503)
            return
        value = int(identifier)
        if value in (2, 4):
            self.send_error(409)
            return
        if value >= history_count:
            self.send_error(404)
            return
        history_deleted.add(value)
        self.send_response(204)
        self.end_headers()

    def log_message(self, *_args):
        pass


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", 19321), Handler).serve_forever()
