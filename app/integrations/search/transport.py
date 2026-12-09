"""Bearer-authenticated REST transport; credential acquisition is caller-owned."""

import asyncio
import json
import socket
from collections.abc import Callable
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

from app.application.deadline import run_deadline
from app.integrations.search.adapter import API_VERSION

SEARCH_MAX_ATTEMPTS = 2
SEARCH_TRANSPORT_CONCURRENCY = 4


class SearchTransportError(RuntimeError):
    """A Search request failed; response bodies and credentials are not exposed."""

    def __init__(self, message, *, category="other", retryable=False):
        super().__init__(message)
        self.category = category
        self.retryable = retryable


class AzureRestTransport:
    def __init__(
        self,
        endpoint: str,
        index_name: str,
        get_bearer_token: Callable[[], str],
        timeout_seconds: float = 30,
    ):
        parsed = urlsplit(endpoint)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.path not in ("", "/")
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("Expected an HTTPS Search service endpoint")
        if not index_name or timeout_seconds <= 0:
            raise ValueError("Invalid Search transport configuration")
        self.url = f"{endpoint.rstrip('/')}/indexes('{quote(index_name, safe='')}')/docs/search.post.search?api-version={API_VERSION}"
        self.get_bearer_token = get_bearer_token
        self.timeout_seconds = timeout_seconds
        self._slots = asyncio.Semaphore(SEARCH_TRANSPORT_CONCURRENCY)

    async def search(self, body: dict) -> dict:
        await self._slots.acquire()
        deadline = run_deadline.get()
        remaining = None if deadline is None else deadline - asyncio.get_running_loop().time()
        if remaining is not None and remaining <= 0:
            self._slots.release()
            raise TimeoutError("run deadline exhausted")
        timeout = self.timeout_seconds if remaining is None else min(self.timeout_seconds, remaining)
        task = asyncio.create_task(asyncio.to_thread(self._search, body, timeout))

        def release(completed):
            self._slots.release()
            if not completed.cancelled():
                completed.exception()  # Observe failures even if the caller was cancelled.

        task.add_done_callback(release)
        return await asyncio.shield(task)

    def _search(self, body: dict, timeout: float) -> dict:
        try:
            token = self.get_bearer_token()
        except Exception:
            raise SearchTransportError("Search bearer credential unavailable", category="authentication") from None
        if not isinstance(token, str) or not token:
            raise SearchTransportError("Search bearer credential unavailable", category="authentication")
        request = Request(
            self.url,
            data=json.dumps(body).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        )
        try:
            with urlopen(request, timeout=timeout) as response:
                return json.load(response)
        except HTTPError as error:
            code = error.code
            retryable = code in {408, 429, 500, 502, 503, 504}
            category = ("authentication" if code in {401, 403} else
                        "rate_limit" if code == 429 else
                        "timeout" if code == 408 else
                        "provider_unavailable" if retryable else "request_error")
            raise SearchTransportError(f"Search returned HTTP {code}", category=category,
                                       retryable=retryable) from None
        except (URLError, TimeoutError, ConnectionError, ValueError) as error:
            reason = error.reason if isinstance(error, URLError) else error
            timed_out = isinstance(reason, TimeoutError)
            connection = isinstance(reason, ConnectionError) or (
                isinstance(reason, socket.gaierror) and reason.errno == socket.EAI_AGAIN)
            category = "timeout" if timed_out else "connection" if connection else "invalid_response"
            raise SearchTransportError("Search request failed", category=category,
                                       retryable=timed_out or connection) from None
