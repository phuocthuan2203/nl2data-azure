"""Decode claims only after the deployment has established the Easy Auth boundary."""

import base64
import binascii
import json
from dataclasses import dataclass

from fastapi import HTTPException, Request

from app.product.contracts import VerifiedIdentity

_CLAIM_TYPES = {
    "sub": "sub",
    "http://schemas.xmlsoap.org/ws/2005/05/identity/claims/nameidentifier": "sub",
    "email": "email",
    "http://schemas.xmlsoap.org/ws/2005/05/identity/claims/emailaddress": "email",
    "email_verified": "email_verified",
    "name": "name",
}


@dataclass(frozen=True)
class IdentityProfile:
    identity: VerifiedIdentity
    display_name: str | None


def _unauthorized() -> HTTPException:
    return HTTPException(status_code=401, detail="Verified Google identity required")


def decode_principal(encoded: str) -> IdentityProfile:
    try:
        if len(encoded) > 32768:
            raise ValueError("principal too large")
        payload = json.loads(base64.b64decode(encoded, validate=True))
        if not isinstance(payload, dict) or payload.get("auth_typ", "").lower() != "google":
            raise ValueError("wrong provider")
        claims = payload["claims"]
        if not isinstance(claims, list) or len(claims) > 256:
            raise ValueError("invalid claims")
        selected = {}
        for claim in claims:
            if not isinstance(claim, dict):
                raise TypeError("invalid claim")
            typ, val = claim.get("typ"), claim.get("val")
            canonical = _CLAIM_TYPES.get(typ) if isinstance(typ, str) else None
            if canonical is not None:
                if canonical in selected or not isinstance(val, str):
                    raise ValueError("ambiguous claim")
                selected[canonical] = val
        subject = selected.get("sub", "")
        if not subject or subject != subject.strip():
            raise ValueError("missing subject")
        verified = selected.get("email_verified", "").lower()
        if verified not in ("true", "false"):
            raise ValueError("missing verified claim")
        email = selected.get("email")
        if not email or email != email.strip() or verified != "true":
            raise ValueError("unverified email")
        return IdentityProfile(VerifiedIdentity("google", subject, email, True),
                               selected.get("name") or None)
    except (ValueError, TypeError, KeyError, AttributeError, binascii.Error, UnicodeDecodeError):
        raise _unauthorized() from None


async def get_identity(request: Request) -> IdentityProfile:
    # The integrator must set this only after verifying ingress isolation and Easy Auth.
    if getattr(request.app.state, "product_easy_auth_trusted", False) is not True:
        raise HTTPException(status_code=503, detail="Identity boundary unavailable")
    values = request.headers.getlist("x-ms-client-principal")
    if len(values) != 1:
        raise _unauthorized()
    return decode_principal(values[0])
