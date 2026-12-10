"""Product UI shell. All data access remains in authenticated product APIs."""

from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse
from fastapi.templating import Jinja2Templates
from app.product.identity.easy_auth import get_identity
from app.product.users.api import current_principal, get_user_service

ROOT = Path(__file__).resolve().parents[2] / "web"
templates = Jinja2Templates(directory=str(ROOT / "templates" / "product"))
router = APIRouter()


@router.get("/", include_in_schema=False)
async def product_home(request: Request):
    return templates.TemplateResponse(request=request, name="index.html", context={})


@router.get("/product/{workspace}", include_in_schema=False)
async def product_workspace(request: Request, workspace: str):
    if workspace not in {"user", "admin"}:
        from fastapi import HTTPException

        raise HTTPException(404)
    return templates.TemplateResponse(request=request, name=f"{workspace}.html", context={})


@router.get("/product/fragments/account", include_in_schema=False)
async def account_fragment(
    request: Request,
    profile=Depends(get_identity),
    principal=Depends(current_principal),
    service=Depends(get_user_service),
):
    account = await service.me(principal)
    account["display_name"] = profile.display_name or account.get("display_name")
    return templates.TemplateResponse(
        request=request, name="account.html", context={"account": account}
    )


@router.get("/product-assets/{asset}", include_in_schema=False)
async def product_asset(asset: str):
    if asset not in {
        "product.css",
        "wireframe-common.js",
        "login-wireframe.js",
        "user-wireframe.js",
        "admin-wireframe.js",
        "evidence-template.html",
    }:
        from fastapi import HTTPException

        raise HTTPException(404)
    return FileResponse(ROOT / "static" / "product" / asset)
