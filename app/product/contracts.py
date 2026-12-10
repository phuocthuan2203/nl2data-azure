"""Contracts shared by product authentication, admission and administration."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from app.contracts.models import RunView, StartRequest


class Role(StrEnum):
    USER = "USER"
    ADMIN = "ADMIN"


class AccountStatus(StrEnum):
    PENDING = "PENDING"
    ACTIVE = "ACTIVE"
    DISABLED = "DISABLED"
    REMOVED = "REMOVED"


@dataclass(frozen=True, slots=True)
class VerifiedIdentity:
    provider: str
    subject: str
    email: str | None
    email_verified: bool

    def __post_init__(self):
        if self.provider != "google" or not self.subject.strip():
            raise ValueError("verified Google subject required")
        if self.email_verified and not (self.email and self.email.strip()):
            raise ValueError("verified email claim requires email")


@dataclass(frozen=True, slots=True)
class Principal:
    user_id: UUID
    role: Role
    status: AccountStatus

    @property
    def owner_id(self) -> str:
        return str(self.user_id)


class IdentityProvider(Protocol):
    async def identity(self) -> VerifiedIdentity: ...


class PrincipalResolver(Protocol):
    async def resolve(self, identity: VerifiedIdentity) -> Principal: ...


class AdmissionService(Protocol):
    async def admit(self, principal: Principal, request: StartRequest, key: str) -> RunView: ...
