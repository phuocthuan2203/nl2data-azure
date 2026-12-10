"""Loopback-only synthetic product UI review harness. Never use for production."""

import os
from datetime import UTC, datetime
from uuid import uuid4

import uvicorn
from fastapi import Request
from fastapi.responses import RedirectResponse

from app.product import dev
from app.contracts.models import TraceSpan, Usage
from app.web.demo import DemoEngine
from app.product.ui.routes import router

url = os.environ["NL2DATA_PRODUCT_DEV_DATABASE_URL"]
if url.rsplit("/", 1)[-1] != "product_dev_disposable":
    raise ValueError("A dedicated product_dev_disposable database is required")
identity = os.environ.get("T3_REVIEW_IDENTITY", "user")
if identity not in {"user", "admin", "other", "none"}:
    raise ValueError("Invalid synthetic identity")


class MeteredDemoEngine(DemoEngine):
    """Deterministic synthetic measurement; opt in only for local UI testing."""

    async def start(self, context):
        if context.original_question.strip().lower() != "refuse":
            now = datetime.now(UTC)
            span_id = uuid4()
            await self.store.save_span(
                TraceSpan(
                    span_id=span_id,
                    run_id=context.run_id,
                    operation="model.invoke",
                    component="llm",
                    status="success",
                    started_at=now,
                    ended_at=now,
                    attributes={"kind": "chat"},
                )
            )
            tokens = 300 if context.original_question.strip().lower() == "costly" else 100
            await self.store.save_usage(
                Usage(
                    invocation_id=uuid4(),
                    run_id=context.run_id,
                    span_id=span_id,
                    model="fixture-chat",
                    deployment="fixture-chat",
                    status="success",
                    input_tokens=tokens,
                    output_tokens=10,
                    cached_tokens=0,
                )
            )
        return await super().start(context)


if os.environ.get("T3_REVIEW_METERED") == "1":
    dev.DemoEngine = MeteredDemoEngine
app = dev.create_dev_app(url)
app.include_router(router)


@app.middleware("http")
async def synthetic_identity(request: Request, call_next):
    """Inject an explicitly selected local fixture identity, never production identity."""
    selected = request.cookies.get("t3_review_identity", identity)
    if selected not in {"user", "admin", "other", "none"}:
        selected = "none"
    request.scope["headers"] = [
        (key, value) for key, value in request.scope["headers"] if key != b"x-dev-identity"
    ] + [(b"x-dev-identity", selected.encode())]
    response = await call_next(request)
    response.headers["X-T3-Local-Review"] = "synthetic"
    return response


@app.get("/__review/identity/{selected}", include_in_schema=False)
async def select_identity(selected: str):
    """Switch fixture identities only in this loopback-only test harness."""
    if selected not in {"user", "admin", "other", "none"}:
        from fastapi import HTTPException

        raise HTTPException(404)
    destination = {"user": "/product/user", "admin": "/product/admin"}.get(selected, "/")
    response = RedirectResponse(destination, status_code=303)
    response.set_cookie("t3_review_identity", selected, httponly=True, samesite="strict")
    return response


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8098)
