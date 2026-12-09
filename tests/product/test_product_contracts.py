from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.product.auth import bootstrap_eligible, require_active, require_admin
from app.product.contracts import AccountStatus, Principal, Role, VerifiedIdentity


def test_identity_and_bootstrap_fail_closed():
    with pytest.raises(ValueError):
        VerifiedIdentity("google", "", None, False)
    with pytest.raises(ValueError):
        VerifiedIdentity("other", "subject", None, False)
    with pytest.raises(ValueError):
        VerifiedIdentity("google", "subject", None, True)
    assert not bootstrap_eligible(VerifiedIdentity("google", "subject", None, False))
    assert not bootstrap_eligible(VerifiedIdentity("google", "subject", "nguyenphuocthuan.itqnu@gmail.com", False))
    assert bootstrap_eligible(VerifiedIdentity("google", "subject", "NGUYENPHUOCTHUAN.ITQNU@gmail.com", True))


def test_persisted_role_and_status_control_authorization():
    admin = Principal(uuid4(), Role.ADMIN, AccountStatus.ACTIVE)
    assert require_admin(admin) == admin
    with pytest.raises(HTTPException):
        require_admin(Principal(uuid4(), Role.USER, AccountStatus.ACTIVE))
    with pytest.raises(HTTPException):
        require_active(Principal(uuid4(), Role.ADMIN, AccountStatus.DISABLED))
