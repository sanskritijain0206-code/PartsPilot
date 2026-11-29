from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional, Any
from pydantic import BaseModel, Field, ConfigDict


class ComponentCategory(str, Enum):
    MICROCONTROLLER = "microcontroller"
    SENSOR = "sensor"
    ACTUATOR = "actuator"
    DISPLAY = "display"
    POWER = "power"
    PASSIVE = "passive"
    INPUT = "input"
    IC = "ic"
    COMMUNICATION = "communication"
    OTHER = "other"


class SpecStatus(str, Enum):
    USER_PROVIDED = "USER_PROVIDED"
    VERIFIED_DATASHEET = "VERIFIED_DATASHEET"
    INFERRED = "INFERRED"
    UNKNOWN = "UNKNOWN"


class InventoryItemBase(BaseModel):
    component_name: str = Field(..., description="Name or common designation of the component")
    category: str = Field(default="other", description="Category of the component")
    model: Optional[str] = Field(None, description="Part number or specific model")
    quantity: int = Field(default=1, ge=1, description="Number of units in inventory")

    # Electrical specifications
    voltage_min: Optional[float] = Field(None, description="Minimum operating voltage (V)")
    voltage_max: Optional[float] = Field(None, description="Maximum operating voltage (V)")
    logic_voltage: Optional[float] = Field(None, description="Operating logic voltage (3.3V or 5.0V)")
    current_draw_ma: Optional[float] = Field(None, description="Typical operating or stall current in mA")
    requires_external_power: bool = Field(default=False, description="True if component draws high current (>100mA)")

    # Interfaces and pinout
    interfaces: List[str] = Field(default_factory=list, description="Supported interfaces: GPIO, PWM, I2C, SPI, UART, ANALOG")
    pin_count: Optional[int] = Field(None, description="Number of pins")
    pin_definitions: Dict[str, str] = Field(default_factory=dict, description="Pin name to function mapping")

    # Datasheet and metadata
    datasheet_url: Optional[str] = Field(None, description="Datasheet reference or link")
    notes: Optional[str] = Field(None, description="User notes or observation")
    spec_status: SpecStatus = Field(default=SpecStatus.INFERRED, description="Status of component specifications")


class InventoryItemCreate(BaseModel):
    component_name: str = Field(..., min_length=1, description="Component name or keyword to identify")
    category: Optional[str] = Field(None, description="Optional category override")
    model: Optional[str] = Field(None, description="Model or part number")
    quantity: int = Field(default=1, ge=1, description="Quantity")

    # Optional manual overrides (if omitted, auto-populated from catalog when known)
    voltage_min: Optional[float] = None
    voltage_max: Optional[float] = None
    logic_voltage: Optional[float] = None
    current_draw_ma: Optional[float] = None
    requires_external_power: Optional[bool] = None
    interfaces: Optional[List[str]] = None
    pin_count: Optional[int] = None
    pin_definitions: Optional[Dict[str, str]] = None
    datasheet_url: Optional[str] = None
    notes: Optional[str] = None


class InventoryItemUpdate(BaseModel):
    component_name: Optional[str] = None
    category: Optional[str] = None
    model: Optional[str] = None
    quantity: Optional[int] = Field(None, ge=1)
    voltage_min: Optional[float] = None
    voltage_max: Optional[float] = None
    logic_voltage: Optional[float] = None
    current_draw_ma: Optional[float] = None
    requires_external_power: Optional[bool] = None
    interfaces: Optional[List[str]] = None
    pin_count: Optional[int] = None
    pin_definitions: Optional[Dict[str, str]] = None
    datasheet_url: Optional[str] = None
    notes: Optional[str] = None
    spec_status: Optional[SpecStatus] = None


class InventoryItemResponse(InventoryItemBase):
    id: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class InventoryImportItem(BaseModel):
    component_name: str
    quantity: int = 1
    category: Optional[str] = None
    model: Optional[str] = None
    notes: Optional[str] = None


class InventoryImportRequest(BaseModel):
    items: Optional[List[InventoryImportItem]] = None
    raw_content: Optional[str] = Field(None, description="Raw CSV or JSON text content to parse")


class InventoryImportResponse(BaseModel):
    imported_count: int
    items: List[InventoryItemResponse]
    warnings: List[str] = Field(default_factory=list)
