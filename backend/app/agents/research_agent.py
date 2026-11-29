from typing import Dict, Any
from app.agents.hardware_state import HardwareWorkflowState
from app.services.component_catalog import ComponentCatalogService


class ComponentResearchAgent:
    """
    Agent 2: Component Research Agent
    Queries verified hardware catalog / datasheets to extract pinouts,
    operating voltages, current draw, interface requirements, and safety limitations.
    """

    @classmethod
    def run(cls, state: HardwareWorkflowState) -> Dict[str, Any]:
        trace_entry = {
            "agent": "ComponentResearchAgent",
            "action": "fetch_datasheets",
            "status": "SUCCESS",
        }

        datasheets: Dict[str, Dict[str, Any]] = {}

        for item in state.normalized_inventory:
            name = item["name"]
            spec = ComponentCatalogService.find_match(name)
            if spec:
                datasheets[name] = {
                    "catalog_id": spec.catalog_id,
                    "name": spec.name,
                    "category": spec.category,
                    "voltage_min": spec.voltage_min,
                    "voltage_max": spec.voltage_max,
                    "logic_voltage": spec.logic_voltage,
                    "is_5v_tolerant": spec.is_5v_tolerant,
                    "current_draw_ma": spec.current_draw_ma,
                    "requires_external_power": spec.requires_external_power,
                    "interfaces": spec.interfaces,
                    "i2c_addresses": spec.i2c_addresses,
                    "pin_count": spec.pin_count,
                    "pin_definitions": spec.pin_definitions,
                    "required_libraries": spec.required_libraries,
                    "limitations": spec.limitations,
                    "datasheet_reference": spec.datasheet_reference,
                    "notes": spec.notes,
                }
            else:
                datasheets[name] = {
                    "catalog_id": None,
                    "name": name,
                    "category": item.get("category", "other"),
                    "voltage_min": item.get("voltage_min"),
                    "voltage_max": item.get("voltage_max"),
                    "logic_voltage": item.get("logic_voltage"),
                    "is_5v_tolerant": False,
                    "current_draw_ma": item.get("current_draw_ma", 20.0),
                    "requires_external_power": item.get("requires_external_power", False),
                    "interfaces": ["GPIO"],
                    "i2c_addresses": [],
                    "pin_count": None,
                    "pin_definitions": {},
                    "required_libraries": [],
                    "limitations": ["Datasheet specifications not cataloged."],
                    "datasheet_reference": "N/A",
                    "notes": "User-supplied or unrecognized component.",
                }

        trace_entry["summary"] = f"Researched datasheets for {len(datasheets)} components."

        return {
            "component_datasheets": datasheets,
            "execution_trace": state.execution_trace + [trace_entry],
        }
