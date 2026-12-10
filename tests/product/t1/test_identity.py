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


def test_rejected_principal_diagnostics_do_not_log_claim_values(caplog):
    subject = "private-subject-sentinel"
    email = "private-email-sentinel@example.test"
    with pytest.raises(HTTPException):
        decode_principal(encoded([
            ("http://schemas.xmlsoap.org/ws/2005/05/identity/claims/nameidentifier", subject),
            ("http://schemas.xmlsoap.org/ws/2005/05/identity/claims/emailaddress", email),
            ("email_verified", "false"),
        ]))
    assert "nameidentifier" in caplog.text
    assert "emailaddress" in caplog.text
    assert subject not in caplog.text
    assert email not in caplog.text
    assert "false" not in caplog.text
