from typing import List, Optional
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app.services.component_catalog import ComponentCatalogService, ComponentSpec

router = APIRouter(prefix="/catalog", tags=["Verified Component Catalog"])


class CatalogItemResponse(BaseModel):
    catalog_id: str
    name: str
    aliases: List[str]
    category: str
    manufacturer: Optional[str] = None
    model: Optional[str] = None
    voltage_min: float
    voltage_max: float
    logic_voltage: float
    is_5v_tolerant: bool
    current_draw_ma: float
    requires_external_power: bool
    interfaces: List[str]
    i2c_addresses: List[str]
    pin_count: Optional[int]
    pin_definitions: dict
    required_libraries: List[str]
    limitations: List[str]
    datasheet_reference: str
    notes: Optional[str]


@router.get("", response_model=List[CatalogItemResponse])
async def list_catalog(
    category: Optional[str] = Query(None, description="Filter catalog by category"),
    search: Optional[str] = Query(None, description="Search catalog by name or keyword"),
):
    items = ComponentCatalogService.list_all()
    if category:
        items = [i for i in items if i.category.lower() == category.lower()]
    if search:
        s = search.lower()
        items = [
            i for i in items
            if s in i.name.lower() or s in i.catalog_id or any(s in a.lower() for a in i.aliases)
        ]
    return [CatalogItemResponse.model_validate(i.model_dump()) for i in items]


@router.get("/{catalog_id}", response_model=CatalogItemResponse)
async def get_catalog_item(catalog_id: str):
    item = ComponentCatalogService.get_by_id(catalog_id)
    if not item:
        raise HTTPException(status_code=404, detail=f"Catalog item '{catalog_id}' not found")
    return CatalogItemResponse.model_validate(item.model_dump())


@router.get("/match/lookup", response_model=Optional[CatalogItemResponse])
async def lookup_match(query: str = Query(..., description="Component name or query to match")):
    match = ComponentCatalogService.find_match(query)
    if not match:
        return None
    return CatalogItemResponse.model_validate(match.model_dump())
