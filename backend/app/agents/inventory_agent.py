from typing import Dict, List, Any
from app.agents.hardware_state import HardwareWorkflowState
from app.services.component_catalog import ComponentCatalogService


class InventoryUnderstandingAgent:
    """
    Agent 1: Inventory Understanding Agent
    Analyzes raw inventory items, normalizes names and categories,
    identifies microcontrollers, and flags missing electrical specs.
    """

    @classmethod
    def run(cls, state: HardwareWorkflowState) -> Dict[str, Any]:
        trace_entry = {
            "agent": "InventoryUnderstandingAgent",
            "action": "normalize_and_categorize",
            "status": "SUCCESS",
        }

        normalized: List[Dict[str, Any]] = []
        microcontrollers: List[str] = []
        categories: Dict[str, List[str]] = {
            "microcontroller": [],
            "sensor": [],
            "actuator": [],
            "display": [],
            "power": [],
            "passive": [],
            "other": [],
        }
        missing_specs: List[str] = []

        for item in state.raw_inventory:
            name = item.get("component_name") or item.get("name") or "Unknown"
            qty = max(1, int(item.get("quantity", 1)))
            cat = item.get("category")
            model = item.get("model")

            # Match against verified catalog
            spec = ComponentCatalogService.find_match(name)
            if spec:
                canon_name = spec.name
                canon_cat = spec.category
                canon_model = spec.model or model
                spec_status = "VERIFIED_DATASHEET"
            else:
                canon_name = name.strip()
                canon_cat = cat or "other"
                canon_model = model
                spec_status = "UNKNOWN"
                missing_specs.append(f"{name}: Unknown electrical ratings and pinout")

            if canon_cat in categories:
                categories[canon_cat].append(canon_name)
            else:
                categories["other"].append(canon_name)

            if canon_cat == "microcontroller":
                microcontrollers.append(canon_name)

            normalized.append({
                "name": canon_name,
                "original_name": name,
                "category": canon_cat,
                "model": canon_model,
                "quantity": qty,
                "spec_status": spec_status,
                "voltage_min": spec.voltage_min if spec else item.get("voltage_min"),
                "voltage_max": spec.voltage_max if spec else item.get("voltage_max"),
                "logic_voltage": spec.logic_voltage if spec else item.get("logic_voltage"),
                "current_draw_ma": spec.current_draw_ma if spec else item.get("current_draw_ma"),
                "requires_external_power": spec.requires_external_power if spec else item.get("requires_external_power", False),
            })

        # If no microcontroller in inventory, note it
        if not microcontrollers:
            trace_entry["note"] = "No microcontroller detected in inventory. Projects will require an MCU."

        trace_entry["summary"] = f"Processed {len(normalized)} items across {len(categories)} categories. Found {len(microcontrollers)} microcontrollers."

        return {
            "normalized_inventory": normalized,
            "available_microcontrollers": microcontrollers,
            "inventory_categories": categories,
            "missing_critical_specs": missing_specs,
            "execution_trace": state.execution_trace + [trace_entry],
        }
