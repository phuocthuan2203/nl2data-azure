"""Owner-authorized, bounded Search-only transport diagnostic."""

import asyncio
import json
import os
import sys
import threading
import time
from urllib.error import HTTPError, URLError

from azure.identity import AzureCliCredential

from app.contracts.models import RetrievalRequest
from app.integrations.search import transport as transport_module
from app.integrations.search.adapter import SearchConfig, build_request
from app.integrations.search.transport import AzureRestTransport, SearchTransportError


def main():
    if sys.argv[1:] != ["--owner-authorized"]:
        print("Owner authorization required; pass --owner-authorized to run six Search requests.")
        return 2
    endpoint = os.environ.get("AZURE_SEARCH_ENDPOINT")
    if not endpoint or os.environ.get("AZURE_SEARCH_INDEX") != "nl2data-financial-r2":
        print("Set AZURE_SEARCH_ENDPOINT and AZURE_SEARCH_INDEX=nl2data-financial-r2.")
        return 2

    local = threading.local()
    original = transport_module.urlopen

    def observed_open(request, timeout):
        try:
            response = original(request, timeout=timeout)
            local.details["http_status"] = response.status
            return response
        except HTTPError as exc:
            local.details.update(exception="HTTPError", http_status=exc.code)
            retry_after = exc.headers.get("Retry-After") if exc.headers else None
            if retry_after and retry_after.isascii() and retry_after.isdecimal():
                local.details["retry_after_seconds"] = int(retry_after)
            raise
        except URLError as exc:
            local.details.update(exception="URLError", reason_class=type(exc.reason).__name__)
            raise
        except Exception as exc:
            local.details["exception"] = type(exc).__name__
            raise

    transport_module.urlopen = observed_open
    credential = AzureCliCredential()
    transport = AzureRestTransport(endpoint, "nl2data-financial-r2", lambda: credential.get_token(
        "https://search.azure.com/.default").token)
    request = RetrievalRequest(question="synthetic diagnostic", history=(), target="financial",
                               knowledge_version="i1-financial-v1", needs=(), max_items=5,
                               token_budget=4000)
    body = build_request(request, "hybrid", SearchConfig(), [1.0] + [0.0] * 1535)
    original_search = transport._search

    def observed_search(body, timeout):
        local.details = {}
        started = time.monotonic()
        try:
            original_search(body, timeout)
            local.details["outcome"] = "success"
        except Exception as exc:
            local.details["outcome"] = "error"
            local.details["raised_class"] = type(exc).__name__
            if isinstance(exc, SearchTransportError) and "exception" not in local.details:
                # This message is generated locally and contains only an exception class.
                message = str(exc)
                if message.startswith("Search request failed (") and message.endswith(")"):
                    name = message[len("Search request failed ("):-1]
                    if name.isidentifier():
                        local.details["exception"] = name
            elif "exception" not in local.details:
                local.details["exception"] = type(exc).__name__
        local.details["elapsed_seconds"] = round(time.monotonic() - started, 3)
        local.details["retries"] = 0
        return local.details

    transport._search = observed_search

    async def run():
        sequential = [await transport.search(body) for _ in range(2)]
        concurrent = await asyncio.gather(*(transport.search(body) for _ in range(4)))
        return {"sequential": sequential, "concurrent": concurrent,
                "request_count": 6, "concurrency": 4, "timeout_seconds": 30}

    try:
        print(json.dumps(asyncio.run(run()), indent=2))
    finally:
        credential.close()
        transport_module.urlopen = original
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        # Do not expose provider messages, endpoint, payload or credential details.
        print(json.dumps({"diagnostic_error_class": type(exc).__name__}))
        sys.exit(1)
