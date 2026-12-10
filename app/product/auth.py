"""Fail-closed authorization helpers for product adapters."""

from fastapi import HTTPException

from app.product.contracts import AccountStatus, Principal, Role, VerifiedIdentity

BOOTSTRAP_EMAIL = "nguyenphuocthuan.itqnu@gmail.com"


def bootstrap_eligible(identity: VerifiedIdentity) -> bool:
    return bool(identity.email_verified and identity.email
                and identity.email.casefold() == BOOTSTRAP_EMAIL)


def require_active(principal: Principal) -> Principal:
    if principal.status != AccountStatus.ACTIVE and not (principal.role == Role.USER and principal.status == AccountStatus.PENDING):
        raise HTTPException(status_code=403, detail="Account unavailable")
    return principal


def require_admin(principal: Principal) -> Principal:
    require_active(principal)
    if principal.role != Role.ADMIN or principal.status != AccountStatus.ACTIVE:
        raise HTTPException(status_code=403, detail="Administrator required")
    return principal


def require_approved(principal: Principal) -> Principal:
    require_active(principal)
    if principal.status != AccountStatus.ACTIVE:
        raise HTTPException(status_code=403, detail="Approval required")
    return principal
