from datetime import datetime
from typing import Optional, List, Dict, Any
from enum import Enum
from app.schemas.common import UTCDateTime
from pydantic import BaseModel, Field, ConfigDict


class DiscrepancyType(str, Enum):
    NONE = "NONE"
    MISSING_IN_CODE = "MISSING_IN_CODE"  # listed in the BOM, not used by the code
    MISSING_IN_BOM = "MISSING_IN_BOM"  # used by the code, not listed in the BOM
    UNUSED = "UNUSED"
    PIN_MISMATCH = "PIN_MISMATCH"
    LIB_MISMATCH = "LIB_MISMATCH"


class BOMRecordBase(BaseModel):
    component_name: str
    part_number: Optional[str] = None
    quantity: Optional[int] = 1
    designator: Optional[str] = None
    detected_in_code: bool = False
    code_references: List[Dict[str, Any]] = Field(default_factory=list)
    discrepancy_type: DiscrepancyType = DiscrepancyType.NONE
    details: Optional[str] = None


class BOMRecordCreate(BOMRecordBase):
    pass


class BOMRecordResponse(BOMRecordBase):
    id: str
    review_id: str
    created_at: UTCDateTime

    model_config = ConfigDict(from_attributes=True)
