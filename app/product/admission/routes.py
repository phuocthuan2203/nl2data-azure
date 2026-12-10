"""Product HTTP adapter; the caller supplies a trusted principal dependency."""

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from sqlalchemy import select

from app.application.run_manager import InvalidTransition, QueueFull
from app.contracts.models import ResumeRequest, StartRequest
from app.persistence.schema import Run
from app.product.admin.schema import AdminSettings
from app.product.admission.service import AdmissionClosed, IdempotencyConflict, InsufficientCredits
from app.product.auth import require_active, require_approved
from app.product.contracts import AccountStatus, Principal, Role
from app.product.evidence.presentation import answer_message
from app.product.evidence.outcome import outcome_category
from app.product.evidence.service import execution_evidence
from app.product.history.service import history
from app.product.schema import Admission, User


def product_runs_router(admission, manager, principal_dependency):
    router = APIRouter(prefix="/api/runs", tags=["product runs"])

    async def current(principal):
        async with manager.store.sessions() as session:
            user = await session.get(User, principal.user_id)
            if user is None:
                raise HTTPException(403, "Account unavailable")
            return require_active(Principal(user.id, Role(user.role), AccountStatus(user.status)))

    async def visible(principal, run_id):
        async with manager.store.sessions() as session:
            found = await session.scalar(select(Run.run_id).join(Admission, Admission.run_id == Run.run_id)
                .where(Run.run_id == run_id, Run.owner_id == principal.owner_id,
                       Admission.user_id == principal.user_id, Admission.deleted_at.is_(None)))
            if found is None:
                raise HTTPException(404, "Run not found")

    @router.delete('/{run_id}', status_code=204)
    async def delete_run(run_id: UUID, principal=Depends(principal_dependency)):
        async with manager.store.sessions.begin() as session:
            user = await session.scalar(select(User).where(User.id == principal.user_id).with_for_update())
            if user is None:
                raise HTTPException(403, "Account unavailable")
            require_active(Principal(user.id, Role(user.role), AccountStatus(user.status)))
            row = await session.scalar(select(Run).where(Run.run_id == run_id,
                Run.owner_id == principal.owner_id).with_for_update())
            if row is None:
                raise HTTPException(404, "Run not found")
            record = await session.scalar(select(Admission).where(Admission.run_id == run_id,
                Admission.user_id == principal.user_id).with_for_update())
            if record is None:
                raise HTTPException(404, "Run not found")
            if record.deleted_at is not None:
                return Response(status_code=204)
            if row.status not in ('COMPLETED', 'FAILED'):
                raise HTTPException(409, "Run is not terminal")
            record.deleted_at = datetime.now(UTC)
        return Response(status_code=204)

    async def invoke(operation):
        try:
            return await operation
        except LookupError as exc:
            raise HTTPException(404, "Run or delivered result not found") from exc
        except (IdempotencyConflict, InvalidTransition) as exc:
            raise HTTPException(409, "Conflicting request") from exc
        except InsufficientCredits as exc:
            raise HTTPException(402, "Insufficient credits") from exc
        except (AdmissionClosed, QueueFull, RuntimeError) as exc:
            raise HTTPException(503, "Run service unavailable") from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    async def present_view(view, principal):
        if principal.status == AccountStatus.PENDING:
            view = view.model_copy(update={"response": None})
            return {**view.model_dump(), 'outcome_category': outcome_category(view)}
        if view.response and view.response.delivered_result_id:
            result = await invoke(manager.result(principal.owner_id, view.run_id))
            view = view.model_copy(update={"response": view.response.model_copy(
                update={"message": answer_message(result.result)})})
        return {**view.model_dump(), 'outcome_category': outcome_category(view)}

    @router.get("/engines")
    async def engines(principal=Depends(principal_dependency)):
        principal = await current(principal)
        async with manager.store.sessions() as session:
            config = await session.get(AdminSettings, 1)
            enabled = set(config.enabled_engines) if config else set()
        return {"engines": sorted(set(manager.engines) & enabled), "profiles": sorted(manager.profiles)}

    @router.post("", status_code=202)
    async def start(body: StartRequest, response: Response, key: str = Header(alias="Idempotency-Key", min_length=1, max_length=128),
                    principal=Depends(principal_dependency)):
        view = await invoke(admission.admit(principal, body, key))
        async with manager.store.sessions() as session:
            credits = await session.scalar(select(User.credits).where(User.id == principal.user_id))
        response.headers["X-Credits-Remaining"] = str(credits)
        return await present_view(view, principal)

    @router.get("")
    async def list_runs(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),
                        principal=Depends(principal_dependency)):
        principal = await current(principal)
        return await invoke(history(manager.store.sessions, principal, limit, offset))

    @router.get("/{run_id}")
    async def poll(run_id: UUID, principal=Depends(principal_dependency)):
        principal = await current(principal)
        await visible(principal, run_id)
        view = await invoke(manager.poll(principal.owner_id, run_id))
        return await present_view(view, principal)

    @router.post("/{run_id}/clarifications", status_code=202)
    async def resume(run_id: UUID, body: ResumeRequest, principal=Depends(principal_dependency)):
        principal = await current(principal)
        await visible(principal, run_id)
        if not body.reply.strip():
            raise HTTPException(422, "Reply must not be blank")
        await invoke(manager.poll(principal.owner_id, run_id))
        return await invoke(admission.resume(principal, run_id, body.reply))

    @router.post("/{run_id}/abandon")
    async def abandon(run_id: UUID, principal=Depends(principal_dependency)):
        principal = await current(principal)
        await visible(principal, run_id)
        await invoke(manager.poll(principal.owner_id, run_id))
        return await invoke(manager.abandon(principal.owner_id, run_id))

    @router.get("/{run_id}/result")
    async def result(run_id: UUID, principal=Depends(principal_dependency)):
        principal = await current(principal)
        await visible(principal, run_id)
        await invoke(manager.poll(principal.owner_id, run_id))
        require_approved(principal)
        return await invoke(manager.result(principal.owner_id, run_id))

    @router.get("/{run_id}/evidence")
    async def evidence(run_id: UUID, principal=Depends(principal_dependency)):
        principal = await current(principal)
        await visible(principal, run_id)
        if principal.status == AccountStatus.PENDING:
            async with manager.store.sessions() as session:
                owned = await session.scalar(select(Run.run_id).where(
                    Run.run_id == run_id, Run.owner_id == principal.owner_id))
            if owned is None:
                raise HTTPException(404, "Run or delivered result not found")
            require_approved(principal)
        return await invoke(execution_evidence(manager, principal.owner_id, run_id))

    return router
