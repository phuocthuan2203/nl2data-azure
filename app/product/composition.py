"""Compose the product routes without exposing the research adapters."""

from fastapi import APIRouter, FastAPI
from sqlalchemy.ext.asyncio import AsyncEngine

from app.application.run_manager import RunManager
from app.product.admission.routes import product_runs_router
from app.product.admission.service import ProductAdmission
from app.product.admin import api as admin_api
from app.product.admin.service import AdminService
from app.product.request_protection import configure_request_protection, origin_of
from app.product.users.api import current_principal, router as user_router
from app.product.users.service import UserService


def configure_product(app: FastAPI, manager: RunManager, engine: AsyncEngine, *,
                      browser_origin: str, easy_auth_boundary_verified: bool = False,
                      allow_insecure_local_origin: bool = False,
                      ui_router: APIRouter | None = None,
                      allowed_new_emails: frozenset[str] | None = None,
                      auto_approved_email: str | None = None) -> None:
    if allow_insecure_local_origin:
        parsed = origin_of(browser_origin, origin_header=True)
        if easy_auth_boundary_verified or parsed is None or parsed[:2] != ("http", "127.0.0.1"):
            raise ValueError("Insecure origin is restricted to local development")
    configure_request_protection(app, browser_origin, require_https=not allow_insecure_local_origin)
    app.state.product_user_service = UserService(engine, allowed_new_emails, auto_approved_email)
    manager.product_concurrency_settings = True
    app.state.product_admin_service = AdminService(engine, manager.engines, effective_runtime_verified=True,
                                                   evidence_manager=manager)
    app.dependency_overrides[admin_api.current_principal] = current_principal
    app.state.product_easy_auth_trusted = easy_auth_boundary_verified is True
    app.include_router(user_router)
    app.include_router(admin_api.router)
    app.include_router(product_runs_router(ProductAdmission(manager), manager, current_principal))

    if ui_router is not None:
        app.include_router(ui_router)
