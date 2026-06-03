import asyncio
from functools import partial

from fastapi import APIRouter
from pydantic import BaseModel

from ...database.database import save_suppliers
from ..web_search import extract_suppliers, search_web

router = APIRouter(prefix="/api/harvest", tags=["harvest"])


class HarvestSearchRequest(BaseModel):
    query: str
    max_results: int = 8


class HarvestSaveRequest(BaseModel):
    suppliers: list[dict]


@router.post("/search")
async def harvest_search(req: HarvestSearchRequest) -> dict:
    loop = asyncio.get_event_loop()
    raw = await loop.run_in_executor(None, partial(search_web, req.query, req.max_results))
    suppliers = await extract_suppliers(req.query, raw)
    return {"suppliers": suppliers, "raw_results": len(raw)}


@router.post("/save")
async def harvest_save(req: HarvestSaveRequest) -> dict:
    saved, skipped = save_suppliers(req.suppliers)
    return {"saved": saved, "skipped": skipped}
