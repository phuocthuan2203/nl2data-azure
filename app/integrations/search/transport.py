"""Bearer-authenticated REST transport; credential acquisition is caller-owned."""

import asyncio
import json
from collections.abc import Callable
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

from app.integrations.search.adapter import API_VERSION


class SearchTransportError(RuntimeError):
    """A Search request failed; response bodies and credentials are not exposed."""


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

    async def search(self, body: dict) -> dict:
        return await asyncio.to_thread(self._search, body)

    def _search(self, body: dict) -> dict:
        token = self.get_bearer_token()
        if not isinstance(token, str) or not token:
            raise SearchTransportError("Search bearer credential unavailable")
        request = Request(
            self.url,
            data=json.dumps(body).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        )
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                return json.load(response)
        except HTTPError as error:
            raise SearchTransportError(f"Search returned HTTP {error.code}") from None
        except (URLError, TimeoutError, ValueError) as error:
            raise SearchTransportError(f"Search request failed ({type(error).__name__})") from None
