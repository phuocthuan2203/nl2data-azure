import asyncio
import base64
import json

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.product.identity.easy_auth import decode_principal, get_identity


def encoded(claims, provider="google"):
    data = {"auth_typ": provider, "claims": [{"typ": k, "val": v} for k, v in claims]}
    return base64.b64encode(json.dumps(data).encode()).decode()


def test_claims_require_google_subject_and_verified_email():
    valid = [("sub", "stable"), ("email", "test@example.com"), ("email_verified", "true"),
             ("name", "Example")]
    profile = decode_principal(encoded(valid))
    assert profile.identity.subject == "stable"
    assert profile.display_name == "Example"
    for claims, provider in [(valid, "other"), (valid[1:], "google"),
                             (valid[:2], "google"),
                             (valid[:2] + [("email_verified", "false")], "google"),
                             (valid + [("sub", "attacker")], "google")]:
        with pytest.raises(Exception) as error:
            decode_principal(encoded(claims, provider))
        assert error.value.status_code == 401
    with pytest.raises(Exception) as error:
        decode_principal("not base64!")
    assert error.value.status_code == 401


def test_headers_fail_closed_until_boundary_explicitly_configured():
    from types import SimpleNamespace

    header = encoded([("sub", "one"), ("email", "test@example.com"),
                      ("email_verified", "true")])
    state = SimpleNamespace()

    def request(headers):
        return Request({"type": "http", "headers": headers,
                        "app": SimpleNamespace(state=state)})

    supplied = [(b"x-ms-client-principal", header.encode())]
    with pytest.raises(HTTPException) as error:
        asyncio.run(get_identity(request(supplied)))
    assert error.value.status_code == 503
    state.product_easy_auth_trusted = True
    with pytest.raises(HTTPException) as error:
        asyncio.run(get_identity(request([])))
    assert error.value.status_code == 401
    assert asyncio.run(get_identity(request(supplied))).identity.subject == "one"
    with pytest.raises(HTTPException) as error:
        asyncio.run(get_identity(request(supplied * 2)))
    assert error.value.status_code == 401


def test_easy_auth_mapped_google_claims_and_ambiguity():
    subject_type = "http://schemas.xmlsoap.org/ws/2005/05/identity/claims/nameidentifier"
    email_type = "http://schemas.xmlsoap.org/ws/2005/05/identity/claims/emailaddress"
    claims = [(subject_type, "stable"), (email_type, "test@example.com"),
              ("email_verified", "true")]
    assert decode_principal(encoded(claims)).identity.subject == "stable"
    for bad in (claims[:2], claims[:2] + [("email_verified", "false")],
                claims + [("sub", "stable")], claims + [("email", "other@example.com")]):
        with pytest.raises(HTTPException) as error:
            decode_principal(encoded(bad))
        assert error.value.status_code == 401
