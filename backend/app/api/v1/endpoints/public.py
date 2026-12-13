"""Public website API. No login. Only safe, published data goes out."""

from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.endpoints.files import pdf_policy, send_file
from app.core.config.ini import public_config
from app.core.database import get_db
from app.core.deps import visitor_keys
from app.core.errors import AppError
from app.schemas.catalog import CategoryOut, ProductOut
from app.schemas.common import Email, OneLine, RequiredPhone
from app.schemas.lead import LeadIn
from app.services import catalog_service, content_service, file_service
from app.services.leads import intake

router = APIRouter()


@router.get("/categories", response_model=list[CategoryOut])
async def categories(db: AsyncSession = Depends(get_db)):
    return await catalog_service.list_categories(db)


@router.get("/categories/{slug}", response_model=CategoryOut)
async def category(slug: str, db: AsyncSession = Depends(get_db)):
    for c in await catalog_service.list_categories(db):
        if c.slug == slug:
            return c
    # Not in the list: hidden or unknown. One answer from one read (asking again could find it switched on since)
    raise AppError(404, "not_found", "Category not found.")


@router.get("/products", response_model=list[ProductOut])
async def products(
    category: str | None = None, best_sellers: bool = False, db: AsyncSession = Depends(get_db)
):
    return await catalog_service.list_products(db, category, best_sellers)


@router.get("/products/{slug}", response_model=ProductOut)
async def product(slug: str, db: AsyncSession = Depends(get_db)):
    return await catalog_service.get_product(db, slug)


@router.post("/leads", status_code=201)
async def create_lead(data: LeadIn, request: Request, db: AsyncSession = Depends(get_db)):
    await intake.create(db, data, *visitor_keys(request))
    return {"status": "received", "message": "Thank you! Our sales team will contact you soon."}


@router.get("/files/{file_id}")
async def public_file(file_id: int, db: AsyncSession = Depends(get_db)):
    """Only files marked public (product images). Everything else is a 404 here."""
    f, url, data = await file_service.download(db, None, file_id, inline=True)
    response = send_file(f, url, data, inline=True)
    # A spec sheet must open in the browser with local storage too (CR22): Chrome's PDF viewer shows nothing for
    # a sandboxed PDF, so a real PDF goes without the sandbox, as in the staff preview (files.py view)
    if url is None:
        response.headers["content-security-policy"] = await pdf_policy(f, data)
    return response


@router.get("/texts")
async def site_texts(db: AsyncSession = Depends(get_db)):
    """Editable page text + SEO (Admin > Website)."""
    return await content_service.texts(db, content_service.PUBLIC_KEYS)


class PartnerIn(BaseModel):
    name: OneLine = Field(min_length=2, max_length=120)
    company: OneLine = Field(default="", max_length=200)
    partner_type: Literal["agent", "broker", "forwarder", "distributor", "other"]
    country: OneLine = Field(min_length=2, max_length=80)
    email: Email
    phone: RequiredPhone = Field(max_length=30)
    message: str = Field(default="", max_length=2000)
    consent: Literal[True]
    website: str = Field(default="", max_length=255)  # honeypot


@router.post("/partners", status_code=201)
async def partner_apply(data: PartnerIn, request: Request, db: AsyncSession = Depends(get_db)):
    await content_service.apply_partner(db, data, *visitor_keys(request))
    return {"status": "received", "message": "Thank you! Our partnerships team will contact you."}


@router.get("/config")
async def config():
    """Feature switches + site name (same as /api/public/config, here for the frontend's API helper)."""
    return public_config()


@router.get("/products/{slug}/files")
async def product_files(slug: str, db: AsyncSession = Depends(get_db)):
    """Files marked "show on website" for this product (photos, spec sheets)."""
    return await file_service.public_files(db, "product", slug)
