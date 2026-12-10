"""Dependencies and router for product composition."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request

from app.product.auth import require_admin
from app.product.contracts import Principal
from app.product.identity.easy_auth import IdentityProfile, get_identity
from app.product.users.service import UserService


def get_user_service(request: Request) -> UserService:
    service = getattr(request.app.state, "product_user_service", None)
    if not isinstance(service, UserService):
        raise HTTPException(status_code=503, detail="User service unavailable")
    return service


async def current_principal(profile: Annotated[IdentityProfile, Depends(get_identity)],
                            service: Annotated[UserService, Depends(get_user_service)]) -> Principal:
    return await service.resolve(profile.identity, profile.display_name)


def admin_principal(principal: Annotated[Principal, Depends(current_principal)]) -> Principal:
    return require_admin(principal)


router = APIRouter()


@router.get("/api/me")
async def me(profile: Annotated[IdentityProfile, Depends(get_identity)],
             principal: Annotated[Principal, Depends(current_principal)],
             service: Annotated[UserService, Depends(get_user_service)]) -> dict:
    result = await service.me(principal)
    result["display_name"] = profile.display_name or result.get("display_name")
    return result
