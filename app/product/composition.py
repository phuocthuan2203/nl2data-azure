"""Compose the product routes without exposing the research adapters."""

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncEngine

from app.application.run_manager import RunManager
from app.product.admission.routes import product_runs_router
from app.product.admission.service import ProductAdmission
from app.product.users.api import current_principal, router as user_router
from app.product.users.service import UserService


def configure_product(app: FastAPI, manager: RunManager, engine: AsyncEngine, *,
                      easy_auth_boundary_verified: bool = False) -> None:
    app.state.product_user_service = UserService(engine)
    app.state.product_easy_auth_trusted = easy_auth_boundary_verified is True
    app.include_router(user_router)
    app.include_router(product_runs_router(ProductAdmission(manager), manager, current_principal))
