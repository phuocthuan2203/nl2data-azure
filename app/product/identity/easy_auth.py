"""Decode claims only after the deployment has established the Easy Auth boundary."""

import base64
import binascii
import json
import logging
from dataclasses import dataclass

from fastapi import HTTPException, Request

from app.product.contracts import VerifiedIdentity

logger = logging.getLogger(__name__)
_DIAGNOSTIC_TYPES = (
    "sub", "email", "email_verified",
    "http://schemas.xmlsoap.org/ws/2005/05/identity/claims/nameidentifier",
    "http://schemas.xmlsoap.org/ws/2005/05/identity/claims/emailaddress",
)


@dataclass(frozen=True)
class IdentityProfile:
    identity: VerifiedIdentity
    display_name: str | None


def _unauthorized() -> HTTPException:
    return HTTPException(status_code=401, detail="Verified Google identity required")


def decode_principal(encoded: str) -> IdentityProfile:
    payload = None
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
            if typ in ("sub", "email", "email_verified", "name"):
                if typ in selected or not isinstance(val, str):
                    raise ValueError("ambiguous claim")
                selected[typ] = val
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
        # Log only a fixed allowlist of claim types and counts, never claim values.
        claims = payload.get("claims") if isinstance(payload, dict) else None
        claims = claims if isinstance(claims, list) and len(claims) <= 256 else []
        counts = {typ: sum(isinstance(claim, dict) and claim.get("typ") == typ
                           for claim in claims) for typ in _DIAGNOSTIC_TYPES}
        provider = payload.get("auth_typ") if isinstance(payload, dict) else None
        logger.warning("Easy Auth principal rejected provider=%s claim_counts=%s",
                       "google" if isinstance(provider, str) and provider.lower() == "google" else "other-or-missing",
                       counts)
        raise _unauthorized() from None


async def get_identity(request: Request) -> IdentityProfile:
    # The integrator must set this only after verifying ingress isolation and Easy Auth.
    if getattr(request.app.state, "product_easy_auth_trusted", False) is not True:
        raise HTTPException(status_code=503, detail="Identity boundary unavailable")
    values = request.headers.getlist("x-ms-client-principal")
    if len(values) != 1:
        raise _unauthorized()
    return decode_principal(values[0])
