"""Product UI shell. All data access remains in authenticated product APIs."""
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse
from fastapi.templating import Jinja2Templates

ROOT = Path(__file__).resolve().parents[2] / "web"
templates = Jinja2Templates(directory=str(ROOT / "templates" / "product"))
router = APIRouter()


@router.get("/", include_in_schema=False)
async def product_home(request: Request):
    return templates.TemplateResponse(request=request, name="index.html", context={})


@router.get("/product-assets/{asset}", include_in_schema=False)
async def product_asset(asset: str):
    if asset not in {"product.css", "product.js"}:
        from fastapi import HTTPException
        raise HTTPException(404)
    return FileResponse(ROOT / "static" / "product" / asset)
