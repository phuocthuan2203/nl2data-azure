"""Loopback-only synthetic product backend for local UI development."""

import os
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Header, HTTPException
from sqlalchemy.ext.asyncio import create_async_engine

from app.application.run_manager import RunManager
from app.contracts.models import ExecutionProfile
from app.persistence.store import Store
from app.product.composition import configure_product
from app.product.contracts import VerifiedIdentity
from app.product.identity.easy_auth import IdentityProfile, get_identity
from app.web.demo import DemoEngine


def create_dev_app(database_url: str, *, port: int = 8098, ui_router=None) -> FastAPI:
    if not 1 <= port <= 65535:
        raise ValueError("Invalid local port")
    db = create_async_engine(database_url)
    store = Store(db)
    profile = ExecutionProfile(name="fixture", version="1", model="fixture",
        max_clarification_turns=1, max_correction_attempts=1, sql_timeout_seconds=1,
        processing_timeout_seconds=10, knowledge_version="fixture", data_version="fixture",
        prompt_version="fixture")
    manager = RunManager(store, {"fixture": DemoEngine(store)}, {"fixture": profile})

    @asynccontextmanager
    async def lifespan(app):
        try:
            await manager.open()
            yield
        finally:
            await manager.close()
            await db.dispose()

    app = FastAPI(lifespan=lifespan)
    configure_product(app, manager, db, browser_origin=f"http://127.0.0.1:{port}",
                      allow_insecure_local_origin=True, ui_router=ui_router)

    async def local_identity(x_dev_identity: str = Header(default="")):
        identities = {
            "admin": ("local-admin", "nguyenphuocthuan.itqnu@gmail.com"),
            "user": ("local-user", "user@example.test"),
            "other": ("local-other", "other@example.test"),
        }
        if x_dev_identity not in identities:
            raise HTTPException(401, "Local identity required")
        subject, email = identities[x_dev_identity]
        return IdentityProfile(VerifiedIdentity("google", subject, email, True), x_dev_identity)

    app.dependency_overrides[get_identity] = local_identity
    return app


def main():
    url = os.environ["NL2DATA_PRODUCT_DEV_DATABASE_URL"]
    if not url.rsplit("/", 1)[-1] == "product_dev_disposable":
        raise ValueError("Use the dedicated disposable product_dev_disposable database")
    uvicorn.run(create_dev_app(url), host="127.0.0.1", port=8098)


if __name__ == "__main__":
    main()
