"""HTTP adapter for the shared run lifecycle."""

from collections.abc import Callable
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from app.application.run_manager import InvalidTransition, QueueFull
from app.contracts.models import ResumeRequest, StartRequest
from app.contracts.ports import RunAPI


def api_router(manager: RunAPI, owner: Callable) -> APIRouter:
    """Bind a manager and a trusted server-side owner dependency."""
    router = APIRouter(prefix="/api/runs", tags=["runs"])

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

    @router.post("", status_code=202)
    async def start(body: StartRequest, owner_id: str = Depends(owner)):
        return await invoke(manager.start(owner_id, body))

    @router.get("/{run_id}")
    async def poll(run_id: UUID, owner_id: str = Depends(owner)):
        return await invoke(manager.poll(owner_id, run_id))

    @router.post("/{run_id}/clarifications", status_code=202)
    async def resume(run_id: UUID, body: ResumeRequest, owner_id: str = Depends(owner)):
        return await invoke(manager.resume(owner_id, run_id, body.reply))

    @router.post("/{run_id}/abandon")
    async def abandon(run_id: UUID, owner_id: str = Depends(owner)):
        return await invoke(manager.abandon(owner_id, run_id))

    @router.get("/{run_id}/result")
    async def result(run_id: UUID, owner_id: str = Depends(owner)):
        return await invoke(manager.result(owner_id, run_id))

    @router.get("/{run_id}/evidence")
    async def evidence(run_id: UUID, owner_id: str = Depends(owner)):
        return await invoke(manager.evidence(owner_id, run_id))

    return router
