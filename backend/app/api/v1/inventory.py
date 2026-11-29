import csv
import io
import json
import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.db.models import InventoryItem
from app.schemas.inventory import (
    InventoryItemCreate,
    InventoryItemUpdate,
    InventoryItemResponse,
    InventoryImportRequest,
    InventoryImportResponse,
    SpecStatus,
)
from app.services.component_catalog import ComponentCatalogService

router = APIRouter(prefix="/inventory", tags=["Hardware Inventory"])


@router.get("", response_model=List[InventoryItemResponse])
async def list_inventory(
    category: Optional[str] = Query(None, description="Filter by component category"),
    search: Optional[str] = Query(None, description="Search by component name or model"),
    db: AsyncSession = Depends(get_db),
):
    query = select(InventoryItem).order_by(InventoryItem.created_at.desc())
    if category:
        query = query.where(InventoryItem.category == category)
    if search:
        search_term = f"%{search}%"
        query = query.where(
            (InventoryItem.component_name.ilike(search_term)) |
            (InventoryItem.model.ilike(search_term))
        )
    result = await db.execute(query)
    return result.scalars().all()


@router.post("", response_model=InventoryItemResponse, status_code=status.HTTP_201_CREATED)
async def create_inventory_item(
    item_in: InventoryItemCreate,
    db: AsyncSession = Depends(get_db),
):
    # Lookup in verified catalog if electrical specs are not fully specified
    catalog_match = ComponentCatalogService.find_match(item_in.component_name)

    spec_status = SpecStatus.UNKNOWN
    category = item_in.category or "other"
    model = item_in.model
    voltage_min = item_in.voltage_min
    voltage_max = item_in.voltage_max
    logic_voltage = item_in.logic_voltage
    current_draw_ma = item_in.current_draw_ma
    requires_external_power = item_in.requires_external_power if item_in.requires_external_power is not None else False
    interfaces = item_in.interfaces or []
    pin_count = item_in.pin_count
    pin_definitions = item_in.pin_definitions or {}
    datasheet_url = item_in.datasheet_url
    notes = item_in.notes

    if catalog_match:
        spec_status = SpecStatus.VERIFIED_DATASHEET
        if not item_in.category:
            category = catalog_match.category
        if not model:
            model = catalog_match.model
        if voltage_min is None:
            voltage_min = catalog_match.voltage_min
        if voltage_max is None:
            voltage_max = catalog_match.voltage_max
        if logic_voltage is None:
            logic_voltage = catalog_match.logic_voltage
        if current_draw_ma is None:
            current_draw_ma = catalog_match.current_draw_ma
        if item_in.requires_external_power is None:
            requires_external_power = catalog_match.requires_external_power
        if not interfaces:
            interfaces = catalog_match.interfaces
        if pin_count is None:
            pin_count = catalog_match.pin_count
        if not pin_definitions:
            pin_definitions = catalog_match.pin_definitions
        if not datasheet_url:
            datasheet_url = catalog_match.datasheet_reference
        if not notes and catalog_match.notes:
            notes = catalog_match.notes
    elif item_in.voltage_min is not None or item_in.logic_voltage is not None:
        spec_status = SpecStatus.USER_PROVIDED

    db_item = InventoryItem(
        component_name=item_in.component_name.strip(),
        category=category,
        model=model,
        quantity=item_in.quantity,
        voltage_min=voltage_min,
        voltage_max=voltage_max,
        logic_voltage=logic_voltage,
        current_draw_ma=current_draw_ma,
        requires_external_power=requires_external_power,
        interfaces=interfaces,
        pin_count=pin_count,
        pin_definitions=pin_definitions,
        datasheet_url=datasheet_url,
        notes=notes,
        spec_status=spec_status.value,
    )
    db.add(db_item)
    await db.commit()
    await db.refresh(db_item)
    return db_item


@router.get("/{component_id}", response_model=InventoryItemResponse)
async def get_inventory_item(
    component_id: str,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(InventoryItem).where(InventoryItem.id == component_id))
    item = result.scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail=f"Component '{component_id}' not found in inventory")
    return item


@router.put("/{component_id}", response_model=InventoryItemResponse)
async def update_inventory_item(
    component_id: str,
    item_update: InventoryItemUpdate,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(InventoryItem).where(InventoryItem.id == component_id))
    item = result.scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail=f"Component '{component_id}' not found in inventory")

    update_data = item_update.model_dump(exclude_unset=True)
    for field, val in update_data.items():
        if field == "spec_status" and val:
            setattr(item, field, val.value if hasattr(val, "value") else str(val))
        else:
            setattr(item, field, val)

    await db.commit()
    await db.refresh(item)
    return item


@router.delete("/{component_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_inventory_item(
    component_id: str,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(InventoryItem).where(InventoryItem.id == component_id))
    item = result.scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail=f"Component '{component_id}' not found in inventory")
    await db.delete(item)
    await db.commit()
    return None


@router.delete("", status_code=status.HTTP_200_OK)
async def clear_inventory(db: AsyncSession = Depends(get_db)):
    result = await db.execute(delete(InventoryItem))
    await db.commit()
    return {"message": "Inventory cleared successfully"}


@router.post("/import", response_model=InventoryImportResponse)
async def import_inventory(
    req: InventoryImportRequest,
    db: AsyncSession = Depends(get_db),
):
    imported_items: List[InventoryItem] = []
    warnings: List[str] = []

    # Case 1: Structured items list passed directly
    items_to_process = []
    if req.items:
        for it in req.items:
            items_to_process.append({
                "name": it.component_name,
                "quantity": it.quantity,
                "category": it.category,
                "model": it.model,
                "notes": it.notes,
            })

    # Case 2: Raw string (CSV or JSON)
    elif req.raw_content:
        raw = req.raw_content.strip()
        if raw.startswith("[") or raw.startswith("{"):
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    parsed = [parsed]
                for p in parsed:
                    name = p.get("component_name") or p.get("name") or p.get("part") or ""
                    if name:
                        items_to_process.append({
                            "name": str(name),
                            "quantity": int(p.get("quantity", 1)),
                            "category": p.get("category"),
                            "model": p.get("model"),
                            "notes": p.get("notes"),
                        })
            except Exception as e:
                raise HTTPException(status_code=400, detail=f"Invalid JSON format: {str(e)}")
        else:
            # Parse as CSV
            try:
                reader = csv.DictReader(io.StringIO(raw))
                if not reader.fieldnames:
                    raise ValueError("No CSV headers detected")
                for row in reader:
                    # Clean header keys
                    clean_row = {k.strip().lower(): v.strip() for k, v in row.items() if k}
                    name = (
                        clean_row.get("component_name") or
                        clean_row.get("name") or
                        clean_row.get("part") or
                        clean_row.get("component") or
                        ""
                    )
                    if not name:
                        continue
                    qty = 1
                    qty_str = clean_row.get("quantity") or clean_row.get("qty") or "1"
                    try:
                        qty = max(1, int(qty_str))
                    except ValueError:
                        qty = 1

                    items_to_process.append({
                        "name": name,
                        "quantity": qty,
                        "category": clean_row.get("category"),
                        "model": clean_row.get("model") or clean_row.get("part_number"),
                        "notes": clean_row.get("notes"),
                    })
            except Exception as e:
                raise HTTPException(status_code=400, detail=f"Failed to parse CSV: {str(e)}")

    if not items_to_process:
        return InventoryImportResponse(imported_count=0, items=[], warnings=["No valid items found to import"])

    # Now create db records with catalog enrichment
    for item_data in items_to_process:
        name = item_data["name"]
        match = ComponentCatalogService.find_match(name)
        spec_status = SpecStatus.UNKNOWN
        cat = item_data.get("category") or "other"
        mod = item_data.get("model")
        vmin, vmax, logic_v, current_ma = None, None, None, None
        ext_power = False
        interfaces = []
        pcount = None
        pdefs = {}
        datasheet = None
        notes = item_data.get("notes")

        if match:
            spec_status = SpecStatus.VERIFIED_DATASHEET
            cat = match.category
            mod = mod or match.model
            vmin = match.voltage_min
            vmax = match.voltage_max
            logic_v = match.logic_voltage
            current_ma = match.current_draw_ma
            ext_power = match.requires_external_power
            interfaces = match.interfaces
            pcount = match.pin_count
            pdefs = match.pin_definitions
            datasheet = match.datasheet_reference
        else:
            warnings.append(f"Component '{name}' not found in verified catalog; marked as UNKNOWN specs.")

        db_item = InventoryItem(
            component_name=name,
            category=cat,
            model=mod,
            quantity=item_data["quantity"],
            voltage_min=vmin,
            voltage_max=vmax,
            logic_voltage=logic_v,
            current_draw_ma=current_ma,
            requires_external_power=ext_power,
            interfaces=interfaces,
            pin_count=pcount,
            pin_definitions=pdefs,
            datasheet_url=datasheet,
            notes=notes,
            spec_status=spec_status.value,
        )
        db.add(db_item)
        imported_items.append(db_item)

    await db.commit()
    for it in imported_items:
        await db.refresh(it)

    return InventoryImportResponse(
        imported_count=len(imported_items),
        items=[InventoryItemResponse.model_validate(it) for it in imported_items],
        warnings=warnings,
    )
