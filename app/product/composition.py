"""Compose the product routes without exposing the research adapters."""

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncEngine

from app.application.run_manager import RunManager
from app.product.admission.routes import product_runs_router
from app.product.admission.service import ProductAdmission
from app.product.admin import api as admin_api
from app.product.admin.service import AdminService
from app.product.users.api import current_principal, router as user_router
from app.product.users.service import UserService


def configure_product(app: FastAPI, manager: RunManager, engine: AsyncEngine, *,
                      easy_auth_boundary_verified: bool = False) -> None:
    app.state.product_user_service = UserService(engine)
    app.state.product_admin_service = AdminService(engine, manager.engines, effective_runtime_verified=True)
    app.dependency_overrides[admin_api.current_principal] = current_principal
    app.state.product_easy_auth_trusted = easy_auth_boundary_verified is True
    app.include_router(user_router)
    app.include_router(admin_api.router)
    app.include_router(product_runs_router(ProductAdmission(manager), manager, current_principal))
