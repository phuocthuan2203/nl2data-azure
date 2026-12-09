"""Protect product mutations against cross-origin browser requests."""

from urllib.parse import urlsplit

from starlette.responses import JSONResponse

SAFE_METHODS = frozenset({'GET', 'HEAD', 'OPTIONS'})


def origin_of(value: str, *, origin_header: bool = False) -> tuple[str, str, int] | None:
    if not value or value != value.strip() or any(ord(ch) < 33 or ord(ch) > 126 for ch in value):
        return None
    try:
        url = urlsplit(value)
        if (url.scheme not in ('http', 'https') or not url.hostname or url.username is not None
                or url.password is not None or url.fragment or '\\' in value):
            return None
        if origin_header and (url.path or url.query):
            return None
        port = url.port
        if port is not None and not 1 <= port <= 65535:
            return None
        host = url.hostname.lower()
        if '%' in host or not host.isascii():
            return None
        return url.scheme, host, port or (443 if url.scheme == 'https' else 80)
    except ValueError:
        return None


def configure_request_protection(app, allowed_origin: str, *, require_https: bool = True):
    expected = origin_of(allowed_origin, origin_header=True)
    if expected is None or (require_https and expected[0] != 'https'):
        raise ValueError('A valid product origin is required')

    @app.middleware('http')
    async def protect_mutations(request, call_next):
        if request.method not in SAFE_METHODS:
            origins = request.headers.getlist('origin')
            if origins:
                actual = origin_of(origins[0], origin_header=True) if len(origins) == 1 else None
            else:
                referers = request.headers.getlist('referer')
                actual = origin_of(referers[0]) if len(referers) == 1 else None
            if actual is None or actual != expected:
                return JSONResponse({'detail': 'Request origin rejected'}, status_code=403,
                                    headers={'Cache-Control': 'no-store'})
        return await call_next(request)
