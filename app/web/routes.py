"""Research interface backed by the same RunAPI as the HTTP adapter."""

import math
from collections.abc import Callable, Sequence
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from app.application.measurement import summarize_usage
from app.application.run_manager import InvalidTransition, QueueFull
from app.contracts.models import RunStatus, StartRequest
from app.contracts.ports import RunAPI
from app.contracts.typed_values import decode_value

templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
PAGE_SIZE = 50


def web_router(
    manager: RunAPI,
    owner: Callable,
    *,
    engines: Sequence[str],
    targets: Sequence[str],
    profiles: Sequence[str],
) -> APIRouter:
    router = APIRouter()

    async def invoke(operation):
        try:
            return await operation
        except LookupError as exc:
            raise HTTPException(404, "Run or delivered result not found") from exc
        except InvalidTransition as exc:
            raise HTTPException(409, str(exc)) from exc
        except QueueFull as exc:
            raise HTTPException(503, "Run queue is full") from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(503, "Run service unavailable") from exc

    @router.get("/")
    async def home(request: Request, owner_id: str = Depends(owner)):
        return templates.TemplateResponse(
            request=request,
            name="index.html",
            context={
                "engines": engines,
                "targets": targets,
                "profiles": profiles,
            },
        )

    @router.post("/runs")
    async def start(
        engine: str = Form(),
        target: str = Form(),
        profile: str = Form(),
        question: str = Form(),
        owner_id: str = Depends(owner),
    ):
        if engine not in engines or target not in targets or profile not in profiles:
            raise HTTPException(422, "Invalid selection")
        if not question.strip():
            raise HTTPException(422, "Question is required")
        run = await invoke(
            manager.start(
                owner_id,
                StartRequest(
                    engine=engine,
                    target=target,
                    profile=profile,
                    question=question,
                ),
            )
        )
        return RedirectResponse(f"/runs/{run.run_id}", status_code=303)

    async def run_context(request, run_id, owner_id, page):
        run = await invoke(manager.poll(owner_id, run_id))
        result = None
        rows = []
        pages = 0
        if run.response and run.response.delivered_result_id:
            result = (await invoke(manager.result(owner_id, run_id))).result
            pages = max(1, math.ceil(result.row_count / PAGE_SIZE))
            if page > pages:
                raise HTTPException(404, "Result page not found")
            rows = [
                [decode_value(cell) for cell in row]
                for row in result.rows[(page - 1) * PAGE_SIZE : page * PAGE_SIZE]
            ]
        return {
            "request": request,
            "run": run,
            "result": result,
            "rows": rows,
            "page": page,
            "pages": pages,
            "active": run.status in (RunStatus.QUEUED, RunStatus.PROCESSING),
        }

    @router.get("/runs/{run_id}")
    async def view(
        request: Request, run_id: UUID, page: int = Query(1, ge=1), owner_id: str = Depends(owner)
    ):
        context = await run_context(request, run_id, owner_id, page)
        return templates.TemplateResponse(request=request, name="run.html", context=context)

    @router.get("/runs/{run_id}/status")
    async def status(request: Request, run_id: UUID, owner_id: str = Depends(owner)):
        context = await run_context(request, run_id, owner_id, 1)
        return templates.TemplateResponse(request=request, name="run-content.html", context=context)

    @router.post("/runs/{run_id}/clarifications")
    async def clarify(run_id: UUID, reply: str = Form(), owner_id: str = Depends(owner)):
        if not reply.strip():
            raise HTTPException(422, "Reply is required")
        await invoke(manager.resume(owner_id, run_id, reply))
        return RedirectResponse(f"/runs/{run_id}", status_code=303)

    @router.get("/runs/{run_id}/evidence")
    async def evidence(request: Request, run_id: UUID, owner_id: str = Depends(owner)):
        data = await invoke(manager.evidence(owner_id, run_id))
        chat_spans = [s for s in data.spans
                      if s.operation == "model.invoke" and s.attributes.get("kind") == "chat"]
        chat_ids = {s.span_id for s in chat_spans}
        chat_usage = [u for u in data.usage if u.span_id in chat_ids]
        chat_summary = summarize_usage(chat_spans, chat_usage) if data.usage_summary else None
        return templates.TemplateResponse(
            request=request,
            name="evidence.html",
            context={
                "evidence": data,
                "chat_summary": chat_summary,
            },
        )

    return router
