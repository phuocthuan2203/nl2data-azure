"""Composition-ready HTTP interface; identity dependency must be supplied by T0."""
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.product.admin.cost import Price
from app.product.admin.service import AdminService
from app.product.auth import require_admin
from app.product.contracts import Principal


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UserChange(Input):
    role: Literal["USER", "ADMIN"] | None = None
    status: Literal["PENDING", "ACTIVE", "DISABLED", "REMOVED"] | None = None
    credits: int | None = Field(default=None, ge=0, strict=True)
    credit_delta: int | None = Field(default=None, strict=True)
    reason: str | None = Field(default=None, max_length=500)


class SettingsChange(Input):
    admission_enabled: bool | None = Field(default=None, strict=True)
    initial_credits: int | None = Field(default=None, ge=0, strict=True)
    enabled_engines: list[str] | None = None
    admission_limit: int | None = Field(default=None, ge=300, le=2147483647, strict=True)
    concurrent_run_limit: int | None = Field(default=None, ge=1, le=5, strict=True)


class PriceInput(Input):
    provider: Literal["azure"]
    model: str = Field(min_length=1, max_length=200)
    deployment: str = Field(min_length=1, max_length=200)
    category: Literal["chat", "embedding"]
    currency: Literal["USD"]
    billing_unit_tokens: int = Field(gt=0, strict=True)
    input_rate: Decimal = Field(ge=0, max_digits=30, decimal_places=12)
    output_rate: Decimal | None = Field(default=None, ge=0, max_digits=30, decimal_places=12)
    cached_input_rate: Decimal | None = Field(default=None, ge=0, max_digits=30, decimal_places=12)
    source: str = Field(min_length=1, max_length=500)
    version: str = Field(min_length=1, max_length=200)
    effective_at: datetime
    region: str = Field(min_length=1, max_length=200)
    deployment_type: str = Field(min_length=1, max_length=200)
    pricing_set: str | None = None
    model_version: str | None = None
    verification_status: str | None = None
    verified_on: str | None = None
    reference_region: str | None = None
    meter_ids: tuple[str, ...] | None = None
    verification_note: str | None = None


async def current_principal() -> Principal:
    raise HTTPException(503, "Product identity not configured")


async def admin(principal: Annotated[Principal, Depends(current_principal)]) -> Principal:
    return require_admin(principal)


async def service(request: Request) -> AdminService:
    result = getattr(request.app.state, "product_admin_service", None)
    if not isinstance(result, AdminService):
        raise HTTPException(503, "Admin service not configured")
    return result


def monetary_response(value, status_code=200):
    return JSONResponse(jsonable_encoder(value, custom_encoder={Decimal: str}), status_code=status_code)


router = APIRouter()
A = Annotated[Principal, Depends(admin)]
P = Annotated[Principal, Depends(current_principal)]
S = Annotated[AdminService, Depends(service)]


@router.get("/api/admin/users")
async def users(actor: A, svc: S, limit: int = Query(50, ge=1, le=200),
                offset: int = Query(0, ge=0), status: Literal["PENDING", "ACTIVE", "DISABLED", "REMOVED"] | None = None,
                role: Literal["USER", "ADMIN"] | None = None, search: str | None = Query(None, max_length=200)):
    return await svc.users(actor, limit=limit, offset=offset, status=status, role=role, search=search)


@router.get("/api/admin/users/{user_id}")
async def user(user_id: UUID, actor: A, svc: S):
    return await svc.user(actor, user_id)


@router.patch("/api/admin/users/{user_id}")
async def change_user(user_id: UUID, body: UserChange, actor: A, svc: S):
    return await svc.change_user(actor, user_id, **body.model_dump())


@router.get("/api/admin/users/{user_id}/credit-activity")
async def user_credit_activity(user_id: UUID, actor: A, svc: S):
    return await svc.credit_activity(actor, user_id)


@router.get("/api/me/credit-activity")
async def my_credit_activity(principal: P, svc: S):
    return await svc.credit_activity(principal, principal.user_id, owner_only=True)


@router.get("/api/admin/settings")
async def settings(actor: A, svc: S):
    return await svc.settings(actor)


@router.patch("/api/admin/settings")
async def change_settings(body: SettingsChange, actor: A, svc: S):
    return await svc.change_settings(actor, **body.model_dump())


@router.get("/api/admin/prices")
async def prices(actor: A, svc: S):
    async with svc.sessions() as session:
        await svc._actor(session, actor)
        from dataclasses import asdict
        return monetary_response({"items": [asdict(p) for p in await svc._prices(session)]})


@router.post("/api/admin/prices", status_code=201)
async def add_price(body: PriceInput, actor: A, svc: S):
    from urllib.parse import urlsplit
    source = urlsplit(body.source)
    if source.scheme != "https" or not source.hostname or source.username or source.password or source.query or source.fragment:
        raise HTTPException(422, "Source must be an HTTPS URL without credentials or query")
    try:
        price = Price(**body.model_dump())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return monetary_response(await svc.add_price(actor, price), status_code=201)


@router.get("/api/admin/runs")
async def runs(actor: A, svc: S, limit: int = Query(50, ge=1, le=200),
               offset: int = Query(0, ge=0), user_id: UUID | None = None,
               engine: str | None = None, status: Literal["QUEUED", "PROCESSING", "WAITING", "COMPLETED", "FAILED"] | None = None,
               search: str | None = Query(None, max_length=200),
               start: AwareDatetime | None = None, end: AwareDatetime | None = None,
               outcome: Literal["answer", "refused", "failed"] | None = None):
    return await svc.runs(actor, limit=limit, offset=offset, user_id=user_id, engine=engine,
                          status=status, outcome=outcome, start=start, end=end, search=search)


@router.get("/api/admin/runs/{run_id}")
async def run_detail(run_id: UUID, actor: A, svc: S):
    return monetary_response(await svc.run_detail(actor, run_id))


@router.get("/api/admin/overview")
@router.get("/api/admin/usage")
async def overview(actor: A, svc: S, start: AwareDatetime | None = None, end: AwareDatetime | None = None,
                   user_id: UUID | None = None, engine: str | None = None):
    return monetary_response(await svc.overview(actor, start=start, end=end, user_id=user_id, engine=engine))


@router.get("/api/runs/{run_id}/usage")
async def own_usage(run_id: UUID, principal: P, svc: S):
    result = await svc.run_detail(principal, run_id, owner_only=True)
    return monetary_response({"run_id": str(run_id), "usage": result["usage"], "durations": result["durations"],
                              "cost": result["cost"], "attempts": result["attempts"]})


@router.get("/api/admin/costs")
async def costs(actor: A, svc: S, group_by: Literal["day", "user", "engine", "category"] = "day",
                start: AwareDatetime | None = None, end: AwareDatetime | None = None,
                user_id: UUID | None = None, engine: str | None = None):
    return monetary_response(await svc.costs(actor, group_by=group_by, start=start, end=end, user_id=user_id, engine=engine))
