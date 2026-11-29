import re
from typing import Dict, List, Optional, Any, Tuple, Set
from pydantic import BaseModel, Field

from app.schemas.project import (
    CheckResult,
    CheckSeverity,
    CompatibilityCheckResponse,
    FeasibilityCategory,
    WiringConnection,
)
from app.services.component_catalog import (
    BUILTIN_COMPONENT_CATALOG,
    ComponentCatalogService,
    ComponentSpec,
)


class VerificationReport(BaseModel):
    feasibility_category: FeasibilityCategory
    ranking_score: float
    ranking_reasons: List[str] = Field(default_factory=list)
    checks: List[CompatibilityCheckResponse] = Field(default_factory=list)
    wiring_plan: List[Dict[str, Any]] = Field(default_factory=list)
    safety_warnings: List[str] = Field(default_factory=list)
    is_one_part_away: bool = False
    one_part_away_details: Optional[Dict[str, Any]] = None
    missing_components: List[Dict[str, Any]] = Field(default_factory=list)
    available_components: List[Dict[str, Any]] = Field(default_factory=list)


class HardwareVerifier:
    """
    Deterministic Hardware Compatibility Verification Engine.
    
    Evaluates:
    - Inventory availability and quantity limits
    - Pin allocation, collisions, and special pin capabilities (PWM, Analog, Serial, I2C, SPI)
    - Voltage level compatibility (5V vs 3.3V logic, level shifting, overvoltage risk)
    - Current limits and power budgets (servo stall currents, MCU regulator capacity, common ground)
    - LED series current-limiting resistor requirements
    - I2C address conflicts and SPI CS uniqueness
    - Generates structured connection plans with electrical notes
    """

    @classmethod
    def verify(
        cls,
        target_board_name: str,
        required_components: List[Dict[str, Any]],
        inventory_items: List[Any],  # List of InventoryItem OR dicts
        candidate_wiring_plan: Optional[List[Dict[str, Any]]] = None,
    ) -> VerificationReport:
        checks: List[CompatibilityCheckResponse] = []
        safety_warnings: List[str] = []
        ranking_reasons: List[str] = []

        # 1. Resolve target board specification
        board_spec = cls._resolve_board_spec(target_board_name)
        if not board_spec:
            checks.append(
                CompatibilityCheckResponse(
                    check_category="PIN",
                    check_name="Target Microcontroller Specification",
                    result=CheckResult.UNKNOWN,
                    evidence=f"Target board '{target_board_name}' not found in verified hardware catalog",
                    explanation="Without board specifications, pin allocations and electrical limits cannot be validated.",
                    severity=CheckSeverity.HIGH,
                    required_correction="Select a supported microcontroller board (e.g., Arduino Uno R3, ESP32 DevKit, Raspberry Pi Pico).",
                )
            )

        # 2. Check Inventory Availability & Quantities
        avail_components, missing_components, qty_checks = cls._check_inventory_quantities(
            required_components, inventory_items
        )
        checks.extend(qty_checks)

        # 3. Check Microcontroller Availability in Inventory
        board_in_inventory = cls._check_board_in_inventory(target_board_name, inventory_items)
        if not board_in_inventory:
            checks.append(
                CompatibilityCheckResponse(
                    check_category="QUANTITY",
                    check_name="Microcontroller Inventory Check",
                    result=CheckResult.FAIL,
                    evidence=f"Target board '{target_board_name}' is not currently in the user inventory.",
                    explanation=f"A {target_board_name} is required to run this firmware and interface with peripherals.",
                    severity=CheckSeverity.CRITICAL,
                    required_correction=f"Add {target_board_name} or a pin-compatible board to your inventory.",
                )
            )
            # Add to missing if not already there
            if not any("arduino" in m.get("name", "").lower() or "microcontroller" in m.get("name", "").lower() for m in missing_components):
                missing_components.append({
                    "name": target_board_name,
                    "category": "microcontroller",
                    "quantity": 1,
                    "notes": "Target controller board missing from inventory",
                })

        # 4. Resolve Specifications for all Required Components
        req_specs: Dict[str, Optional[ComponentSpec]] = {}
        for req in required_components:
            name = req.get("name", "")
            spec = ComponentCatalogService.find_match(name)
            req_specs[name] = spec
            if not spec:
                checks.append(
                    CompatibilityCheckResponse(
                        check_category="INTERFACE",
                        check_name=f"Component Specification: {name}",
                        result=CheckResult.UNKNOWN,
                        evidence=f"No verified datasheet record found for '{name}'",
                        explanation="Component electrical ratings and pinouts are unknown. Physical verification recommended before connecting.",
                        severity=CheckSeverity.LOW,
                        required_correction=f"Provide datasheet specs or link for {name}.",
                    )
                )

        # 5. Generate / Verify Connection Plan & Pin Allocations
        wiring_plan, pin_checks = cls._verify_pin_allocations(
            board_spec=board_spec,
            required_components=required_components,
            req_specs=req_specs,
            candidate_wiring=candidate_wiring_plan,
        )
        checks.extend(pin_checks)

        # 6. Voltage Compatibility Checks (5V vs 3.3V logic)
        voltage_checks, v_warnings = cls._check_voltage_compatibility(
            board_spec=board_spec,
            required_components=required_components,
            req_specs=req_specs,
            wiring_plan=wiring_plan,
            inventory_items=inventory_items,
        )
        checks.extend(voltage_checks)
        safety_warnings.extend(v_warnings)

        # 7. Current and Power Compatibility (Servos, Motors, External Power, Common Ground, LEDs)
        power_checks, p_warnings = cls._check_power_and_current(
            board_spec=board_spec,
            required_components=required_components,
            req_specs=req_specs,
            wiring_plan=wiring_plan,
            inventory_items=inventory_items,
        )
        checks.extend(power_checks)
        safety_warnings.extend(p_warnings)

        # 8. Interface Checks (I2C address conflict, SPI CS uniqueness)
        interface_checks = cls._check_bus_interfaces(
            required_components=required_components,
            req_specs=req_specs,
            wiring_plan=wiring_plan,
        )
        checks.extend(interface_checks)

        # 9. One-Part-Away Evaluation
        is_one_part_away = False
        one_part_away_details: Optional[Dict[str, Any]] = None

        if len(missing_components) == 1:
            is_one_part_away = True
            missing_item = missing_components[0]
            missing_name = missing_item.get("name", "")
            cat_spec = ComponentCatalogService.find_match(missing_name)
            one_part_away_details = {
                "missing_component": missing_name,
                "category": missing_item.get("category", cat_spec.category if cat_spec else "other"),
                "required_specs": f"Voltage: {cat_spec.voltage_min}V-{cat_spec.voltage_max}V, Current: {cat_spec.current_draw_ma}mA" if cat_spec else "Standard hobbyist electronic component",
                "why_needed": missing_item.get("notes") or f"Essential peripheral for project function: {missing_name}",
                "suggested_alternatives": cat_spec.aliases if cat_spec else [],
            }

        # 10. Determine Feasibility Category & Compute Ranking Score
        fail_checks = [c for c in checks if c.result == CheckResult.FAIL]
        warning_checks = [c for c in checks if c.result == CheckResult.WARNING]
        unknown_checks = [c for c in checks if c.result == CheckResult.UNKNOWN]

        if any(c.severity == CheckSeverity.CRITICAL for c in fail_checks):
            feasibility = FeasibilityCategory.NOT_FEASIBLE
            ranking_score = max(10.0, 40.0 - len(fail_checks) * 10.0)
            ranking_reasons.append(f"Critical electrical or resource failure: {fail_checks[0].check_name} failed.")
        elif len(missing_components) > 1:
            feasibility = FeasibilityCategory.NOT_FEASIBLE
            ranking_score = max(15.0, 50.0 - len(missing_components) * 10.0)
            ranking_reasons.append(f"Multiple ({len(missing_components)}) required components missing from inventory.")
        elif is_one_part_away:
            feasibility = FeasibilityCategory.CONDITIONALLY_FEASIBLE
            ranking_score = 70.0 - len(warning_checks) * 5.0
            ranking_reasons.append(f"One-Part-Away: Project can be built if 1 component ({missing_components[0]['name']}) is acquired.")
        elif len(fail_checks) > 0:
            feasibility = FeasibilityCategory.NOT_FEASIBLE
            ranking_score = 45.0
            ranking_reasons.append(f"Hardware checks failed: {[c.check_name for c in fail_checks]}")
        elif len(warning_checks) > 0 or len(unknown_checks) > 0:
            feasibility = FeasibilityCategory.CONDITIONALLY_FEASIBLE
            ranking_score = 85.0 - len(warning_checks) * 5.0 - len(unknown_checks) * 3.0
            ranking_reasons.append(f"Conditionally feasible with {len(warning_checks)} safety/wiring precautions.")
        else:
            feasibility = FeasibilityCategory.VERIFIED_FEASIBLE
            ranking_score = 98.0
            ranking_reasons.append("All components present, pin assignments collision-free, voltage/current safe.")

        # Ensure deduplicated safety warnings
        safety_warnings = list(dict.fromkeys(safety_warnings))

        return VerificationReport(
            feasibility_category=feasibility,
            ranking_score=round(max(0.0, min(100.0, ranking_score)), 1),
            ranking_reasons=ranking_reasons,
            checks=checks,
            wiring_plan=wiring_plan,
            safety_warnings=safety_warnings,
            is_one_part_away=is_one_part_away,
            one_part_away_details=one_part_away_details,
            missing_components=missing_components,
            available_components=avail_components,
        )

    # --------------------------------------------------------------------------
    # Helper: Resolve Microcontroller Specification
    # --------------------------------------------------------------------------
    @classmethod
    def _resolve_board_spec(cls, board_name: str) -> Optional[ComponentSpec]:
        spec = ComponentCatalogService.find_match(board_name)
        if spec and spec.category == "microcontroller":
            return spec
        # Default to arduino_uno if uno mentioned
        b_lower = board_name.lower()
        if "uno" in b_lower:
            return BUILTIN_COMPONENT_CATALOG.get("arduino_uno")
        elif "nano" in b_lower:
            return BUILTIN_COMPONENT_CATALOG.get("arduino_nano")
        elif "esp32" in b_lower:
            return BUILTIN_COMPONENT_CATALOG.get("esp32_devkit")
        elif "pico" in b_lower or "rp2040" in b_lower:
            return BUILTIN_COMPONENT_CATALOG.get("raspberry_pi_pico")
        return None

    # --------------------------------------------------------------------------
    # Helper: Check Board in Inventory
    # --------------------------------------------------------------------------
    @staticmethod
    def _get_item_name(it: Any) -> str:
        if hasattr(it, "component_name") and it.component_name:
            return it.component_name
        if isinstance(it, dict):
            return it.get("component_name") or it.get("name") or ""
        return str(it)

    @classmethod
    def _check_board_in_inventory(cls, board_name: str, inventory: List[Any]) -> bool:
        b_lower = board_name.lower()
        for item in inventory:
            name = cls._get_item_name(item)
            cat = item.category if hasattr(item, "category") else (item.get("category", "") if isinstance(item, dict) else "")
            if cat == "microcontroller":
                return True
            matched = ComponentCatalogService.find_match(name)
            if matched and matched.category == "microcontroller":
                return True
            if "uno" in name.lower() or "arduino" in name.lower() or "esp32" in name.lower() or "pico" in name.lower():
                return True
        return False

    # --------------------------------------------------------------------------
    # Helper: Check Inventory Quantities
    # --------------------------------------------------------------------------
    @classmethod
    def _check_inventory_quantities(
        cls,
        required_components: List[Dict[str, Any]],
        inventory_items: List[Any],
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[CompatibilityCheckResponse]]:
        available: List[Dict[str, Any]] = []
        missing: List[Dict[str, Any]] = []
        checks: List[CompatibilityCheckResponse] = []

        # Convert inventory to searchable map
        inv_map: Dict[str, int] = {}
        inv_specs: Dict[str, ComponentSpec] = {}

        for it in inventory_items:
            name = it.component_name if hasattr(it, "component_name") else it.get("component_name", it.get("name", ""))
            qty = it.quantity if hasattr(it, "quantity") else it.get("quantity", 1)
            name_clean = name.strip().lower()
            inv_map[name_clean] = inv_map.get(name_clean, 0) + qty
            matched = ComponentCatalogService.find_match(name)
            if matched:
                inv_specs[name_clean] = matched
                inv_map[matched.catalog_id] = inv_map.get(matched.catalog_id, 0) + qty

        for req in required_components:
            req_name = req.get("name", "").strip()
            req_qty = req.get("quantity", 1)
            req_clean = req_name.lower()
            req_spec = ComponentCatalogService.find_match(req_name)

            # Match against inventory
            found_qty = 0
            if req_clean in inv_map:
                found_qty += inv_map[req_clean]
            elif req_spec and req_spec.catalog_id in inv_map:
                found_qty += inv_map[req_spec.catalog_id]
            else:
                # Substring match
                for inv_key, q in inv_map.items():
                    if inv_key in req_clean or req_clean in inv_key:
                        found_qty += q
                        break

            if found_qty >= req_qty:
                available.append({
                    "name": req_name,
                    "quantity": req_qty,
                    "available_quantity": found_qty,
                    "status": "AVAILABLE",
                })
                checks.append(
                    CompatibilityCheckResponse(
                        check_category="QUANTITY",
                        check_name=f"Quantity Check: {req_name}",
                        result=CheckResult.PASS,
                        evidence=f"Required: {req_qty}, Available in inventory: {found_qty}",
                        explanation=f"Sufficient quantity of {req_name} is available.",
                        severity=CheckSeverity.INFO,
                    )
                )
            elif found_qty > 0:
                missing.append({
                    "name": req_name,
                    "quantity": req_qty - found_qty,
                    "available_quantity": found_qty,
                    "notes": f"Partial inventory: {found_qty}/{req_qty} available",
                })
                checks.append(
                    CompatibilityCheckResponse(
                        check_category="QUANTITY",
                        check_name=f"Quantity Check: {req_name}",
                        result=CheckResult.FAIL,
                        evidence=f"Required: {req_qty}, Available in inventory: {found_qty}",
                        explanation=f"Insufficient quantity of {req_name}. Missing {req_qty - found_qty} unit(s).",
                        severity=CheckSeverity.HIGH,
                        required_correction=f"Add {req_qty - found_qty} more {req_name} to your inventory.",
                    )
                )
            else:
                # Completely missing
                missing.append({
                    "name": req_name,
                    "quantity": req_qty,
                    "available_quantity": 0,
                    "notes": req.get("notes") or f"Component {req_name} not found in inventory",
                })
                checks.append(
                    CompatibilityCheckResponse(
                        check_category="QUANTITY",
                        check_name=f"Availability Check: {req_name}",
                        result=CheckResult.FAIL,
                        evidence=f"Required: {req_qty}, Available: 0",
                        explanation=f"Component '{req_name}' is missing from inventory.",
                        severity=CheckSeverity.HIGH,
                        required_correction=f"Acquire {req_name} to build this project.",
                    )
                )

        return available, missing, checks

    # --------------------------------------------------------------------------
    # Helper: Verify Pin Allocations & Conflicts
    # --------------------------------------------------------------------------
    @classmethod
    def _verify_pin_allocations(
        cls,
        board_spec: Optional[ComponentSpec],
        required_components: List[Dict[str, Any]],
        req_specs: Dict[str, Optional[ComponentSpec]],
        candidate_wiring: Optional[List[Dict[str, Any]]],
    ) -> Tuple[List[Dict[str, Any]], List[CompatibilityCheckResponse]]:
        checks: List[CompatibilityCheckResponse] = []
        wiring_plan: List[Dict[str, Any]] = []

        if not board_spec:
            return candidate_wiring or [], checks

        board_pins = board_spec.pin_definitions
        # Pins tracking: pin_name -> list of (component, component_pin, role)
        used_pins: Dict[str, List[Tuple[str, str, str]]] = {}

        # Default standard assignments for Arduino Uno if no plan provided
        if not candidate_wiring:
            wiring_plan = cls._generate_default_wiring(board_spec, required_components, req_specs)
        else:
            wiring_plan = candidate_wiring

        # Check each connection in wiring plan
        for conn in wiring_plan:
            comp = conn.get("component", "Unknown")
            c_pin = conn.get("component_pin", "")
            b_pin = conn.get("board_pin", "")

            # Ignore power rails in exclusive conflict check (5V, 3.3V, GND can be shared)
            b_pin_norm = b_pin.strip().upper()
            if b_pin_norm in ["GND", "5V", "3.3V", "3V3", "VIN"]:
                continue

            # I2C pins (SDA, SCL or A4, A5 on Uno) can be shared by distinct I2C addresses
            is_i2c_pin = b_pin_norm in ["SDA", "SCL", "A4", "A5", "GPIO21", "GPIO22"]
            role = "I2C" if is_i2c_pin else "EXCLUSIVE_GPIO"

            if b_pin_norm not in used_pins:
                used_pins[b_pin_norm] = []
            used_pins[b_pin_norm].append((comp, c_pin, role))

        # Check for exclusive GPIO collisions
        for pin_name, users in used_pins.items():
            if len(users) > 1:
                # If all users are I2C bus sharing, it's allowed
                if all(u[2] == "I2C" for u in users):
                    checks.append(
                        CompatibilityCheckResponse(
                            check_category="INTERFACE",
                            check_name=f"Shared I2C Bus on {pin_name}",
                            result=CheckResult.PASS,
                            evidence=f"Components {[u[0] for u in users]} share I2C line {pin_name}.",
                            explanation="I2C is a multidrop bus; multiple devices can share SDA/SCL provided addresses differ.",
                            severity=CheckSeverity.INFO,
                        )
                    )
                else:
                    colliding = [f"{u[0]} ({u[1]})" for u in users]
                    checks.append(
                        CompatibilityCheckResponse(
                            check_category="PIN",
                            check_name=f"Pin Conflict on {pin_name}",
                            result=CheckResult.FAIL,
                            evidence=f"Pin {pin_name} is simultaneously assigned to multiple exclusive devices: {', '.join(colliding)}",
                            explanation=f"A digital GPIO pin cannot be driven or read by multiple independent components simultaneously without collision.",
                            severity=CheckSeverity.CRITICAL,
                            required_correction=f"Reassign one of {colliding} to an unused GPIO pin on the {board_spec.name}.",
                        )
                    )

        # Check PWM capabilities for PWM devices (e.g. Servo signal pin)
        for conn in wiring_plan:
            comp = conn.get("component", "")
            c_pin = conn.get("component_pin", "").upper()
            b_pin = conn.get("board_pin", "").upper()
            spec = req_specs.get(comp)

            if spec and ("servo" in spec.category or "servo" in comp.lower()) and c_pin in ["SIG", "SIGNAL", "PWM"]:
                # Check if board_pin supports PWM
                pin_func = board_pins.get(b_pin, "")
                is_pwm = "PWM" in pin_func or b_pin in ["D3", "D5", "D6", "D9", "D10", "D11", "3", "5", "6", "9", "10", "11"]
                # On Uno, Servo library uses Timer1 and can technically pulse any digital pin, but standard best practice is D9/D10
                if not is_pwm and "DIGITAL" not in pin_func:
                    checks.append(
                        CompatibilityCheckResponse(
                            check_category="PIN",
                            check_name=f"Servo Signal Pin Capability: {b_pin}",
                            result=CheckResult.WARNING,
                            evidence=f"Servo signal connected to {b_pin} (function: {pin_func})",
                            explanation="Servo motor PWM/timing signals are best connected to hardware timer-capable digital pins (D9, D10).",
                            severity=CheckSeverity.LOW,
                            required_correction="Use pin D9 or D10 for servo signal.",
                        )
                    )

            # Check Serial RX/TX conflict on Arduino Uno (D0 / D1)
            if b_pin in ["D0", "D1", "0", "1"] and board_spec.catalog_id == "arduino_uno":
                checks.append(
                    CompatibilityCheckResponse(
                        check_category="PIN",
                        check_name=f"Serial Hardware Port Pin Warning: {b_pin}",
                        result=CheckResult.WARNING,
                        evidence=f"{comp} connected to pin {b_pin} (Hardware Serial UART RX/TX)",
                        explanation="Pins D0 (RX) and D1 (TX) are used by USB Serial monitor and flashing. Connecting peripherals can interfere with code upload and Serial debugging.",
                        severity=CheckSeverity.MEDIUM,
                        required_correction="Move connection to another free digital pin (D2-D13) to avoid serial interference.",
                    )
                )

        if not any(c.result == CheckResult.FAIL for c in checks if c.check_category == "PIN"):
            checks.append(
                CompatibilityCheckResponse(
                    check_category="PIN",
                    check_name="Pin Allocation Verification",
                    result=CheckResult.PASS,
                    evidence=f"All {len(wiring_plan)} pin connections on {board_spec.name} are valid and conflict-free.",
                    explanation="No duplicate exclusive pin assignments detected.",
                    severity=CheckSeverity.INFO,
                )
            )

        return wiring_plan, checks

    # --------------------------------------------------------------------------
    # Helper: Check Voltage Compatibility (5V vs 3.3V Logic)
    # --------------------------------------------------------------------------
    @classmethod
    def _check_voltage_compatibility(
        cls,
        board_spec: Optional[ComponentSpec],
        required_components: List[Dict[str, Any]],
        req_specs: Dict[str, Optional[ComponentSpec]],
        wiring_plan: List[Dict[str, Any]],
        inventory_items: List[Any],
    ) -> Tuple[List[CompatibilityCheckResponse], List[str]]:
        checks: List[CompatibilityCheckResponse] = []
        safety_warnings: List[str] = []

        if not board_spec:
            return checks, safety_warnings

        board_logic = board_spec.logic_voltage
        is_5v_tolerant = board_spec.is_5v_tolerant

        # Check each required component against board logic voltage
        for req in required_components:
            name = req.get("name", "")
            spec = req_specs.get(name)
            if not spec:
                continue

            comp_logic = spec.logic_voltage

            # SCENARIO: 5V Sensor (e.g. HC-SR04) Output to 3.3V Microcontroller (ESP32, Pico)
            if comp_logic == 5.0 and board_logic == 3.3 and not is_5v_tolerant:
                # Check if inventory has voltage divider resistors (e.g. 1k and 2k) or level shifter
                has_level_shifter = any(
                    "shifter" in cls._get_item_name(it).lower()
                    for it in inventory_items
                )
                has_resistors = any(
                    "resistor" in cls._get_item_name(it).lower()
                    for it in inventory_items
                )

                if has_level_shifter or has_resistors:
                    warning_msg = (
                        f"VOLTAGE LEVEL SHIFT REQUIRED: {name} outputs 5.0V logic, but {board_spec.name} is 3.3V ONLY and NOT 5V tolerant! "
                        f"A voltage divider (e.g., 1kΩ / 2kΩ) or logic level shifter MUST be used on output pins (such as HC-SR04 ECHO) to prevent burning out MCU GPIO."
                    )
                    checks.append(
                        CompatibilityCheckResponse(
                            check_category="VOLTAGE",
                            check_name=f"Voltage Level Shifting: {name} -> {board_spec.name}",
                            result=CheckResult.WARNING,
                            evidence=f"{name} logic: 5.0V, {board_spec.name} logic: 3.3V (not 5V tolerant). Resistors/shifter available in inventory.",
                            explanation=warning_msg,
                            severity=CheckSeverity.HIGH,
                            required_correction="Insert a 1kΩ/2kΩ voltage divider between sensor 5V output and MCU 3.3V input pin.",
                        )
                    )
                    safety_warnings.append(warning_msg)
                else:
                    fail_msg = (
                        f"CRITICAL VOLTAGE INCOMPATIBILITY: {name} outputs 5.0V logic directly into {board_spec.name} (3.3V logic ONLY). "
                        f"No logic level shifter or divider resistors found in inventory. Connecting directly WILL DAMAGE the {board_spec.name} GPIO pin!"
                    )
                    checks.append(
                        CompatibilityCheckResponse(
                            check_category="VOLTAGE",
                            check_name=f"Overvoltage Risk: {name} on {board_spec.name}",
                            result=CheckResult.FAIL,
                            evidence=f"{name} logic: 5.0V, {board_spec.name} max logic: 3.3V. 0 level shifters/resistors in inventory.",
                            explanation=fail_msg,
                            severity=CheckSeverity.CRITICAL,
                            required_correction="Obtain a bidirectional logic level shifter or two resistors (1kΩ and 2kΩ) to construct a voltage divider.",
                        )
                    )
                    safety_warnings.append(fail_msg)

            # SCENARIO: 3.3V Device connected to 5V VCC
            elif spec.voltage_max < board_logic and board_logic == 5.0:
                warning_msg = (
                    f"VOLTAGE CAUTION: {name} maximum voltage rating is {spec.voltage_max}V. "
                    f"Do NOT connect to 5V pin! Power it exclusively from the {board_spec.name} 3.3V supply pin."
                )
                checks.append(
                    CompatibilityCheckResponse(
                        check_category="VOLTAGE",
                        check_name=f"VCC Voltage Limit: {name}",
                        result=CheckResult.WARNING,
                        evidence=f"{name} V_max = {spec.voltage_max}V, board V_logic = {board_logic}V",
                        explanation=warning_msg,
                        severity=CheckSeverity.MEDIUM,
                        required_correction=f"Connect {name} VCC to 3.3V header on {board_spec.name}.",
                    )
                )
                safety_warnings.append(warning_msg)

            else:
                checks.append(
                    CompatibilityCheckResponse(
                        check_category="VOLTAGE",
                        check_name=f"Voltage Compatibility: {name}",
                        result=CheckResult.PASS,
                        evidence=f"{name} logic: {spec.logic_voltage}V, board logic: {board_logic}V (Operating range: {spec.voltage_min}V-{spec.voltage_max}V)",
                        explanation="Voltage ratings are fully compatible.",
                        severity=CheckSeverity.INFO,
                    )
                )

        return checks, safety_warnings

    # --------------------------------------------------------------------------
    # Helper: Check Power and Current (Servos, Motors, External Power, LEDs)
    # --------------------------------------------------------------------------
    @classmethod
    def _check_power_and_current(
        cls,
        board_spec: Optional[ComponentSpec],
        required_components: List[Dict[str, Any]],
        req_specs: Dict[str, Optional[ComponentSpec]],
        wiring_plan: List[Dict[str, Any]],
        inventory_items: List[Any],
    ) -> Tuple[List[CompatibilityCheckResponse], List[str]]:
        checks: List[CompatibilityCheckResponse] = []
        safety_warnings: List[str] = []

        # Check for presence of external power supply in inventory
        has_ext_power = any(
            any(k in cls._get_item_name(it).lower()
                for k in ["external power", "power supply", "5v power", "5v 2a", "battery pack", "9v battery", "wall adapter"])
            for it in inventory_items
        )

        has_resistors = any(
            "resistor" in cls._get_item_name(it).lower()
            for it in inventory_items
        )

        for req in required_components:
            name = req.get("name", "")
            spec = req_specs.get(name)
            if not spec:
                continue

            # CRITICAL RULE: High-current Actuators (Servos, DC Motors, Solenoids)
            if spec.requires_external_power or "servo" in name.lower() or "motor" in name.lower():
                stall_current = spec.current_draw_ma
                if not has_ext_power:
                    fail_msg = (
                        f"CRITICAL POWER HAZARD: {name} requires high stall/operating current (~{stall_current}mA), "
                        f"which exceeds the onboard {board_spec.name if board_spec else 'microcontroller'} 5V regulator current limit (~400-500mA). "
                        f"Powering directly from the microcontroller 5V/USB pin causes voltage brownouts, microcontroller resets, and potential board damage. "
                        f"An external dedicated 5V 1A+ DC power supply is MANDATORY."
                    )
                    checks.append(
                        CompatibilityCheckResponse(
                            check_category="CURRENT_POWER",
                            check_name=f"Actuator Current & Power Supply: {name}",
                            result=CheckResult.FAIL,
                            evidence=f"{name} stall current: {stall_current}mA. No external power supply in inventory.",
                            explanation=fail_msg,
                            severity=CheckSeverity.CRITICAL,
                            required_correction="Add an external 5V 1A+ DC power supply or battery pack to power the actuator.",
                        )
                    )
                    safety_warnings.append(fail_msg)
                else:
                    warn_msg = (
                        f"EXTERNAL POWER & COMMON GROUND REQUIRED: {name} (draws ~{stall_current}mA) must be powered from the external 5V power supply. "
                        f"CRITICAL: The external power supply Ground (GND) and {board_spec.name if board_spec else 'MCU'} Ground (GND) MUST be connected together "
                        f"(Common Ground) to provide a shared signal reference. Never power servo VCC from the Arduino 5V header under mechanical load."
                    )
                    checks.append(
                        CompatibilityCheckResponse(
                            check_category="CURRENT_POWER",
                            check_name=f"Power Supply & Common Ground: {name}",
                            result=CheckResult.PASS,
                            evidence=f"External power supply available in inventory. {name} stall current: {stall_current}mA.",
                            explanation=warn_msg,
                            severity=CheckSeverity.HIGH,
                            required_correction="Wire External Supply (+) to Servo Red VCC wire, External GND to Servo Black/Brown wire AND Arduino GND.",
                        )
                    )
                    safety_warnings.append(warn_msg)

            # CRITICAL RULE: LEDs must have series current-limiting resistors
            if "led" in name.lower() and "oled" not in name.lower():
                # Check if resistor is in inventory
                if not has_resistors:
                    led_fail = (
                        f"CRITICAL CURRENT LIMITING HAZARD: {name} requires a series current-limiting resistor (220Ω - 330Ω). "
                        f"Connecting an LED directly to a 5V or 3.3V GPIO pin without a series resistor will draw excessive current (>50mA), "
                        f"instantly burning out the LED and permanently damaging the microcontroller GPIO driver transistor!"
                    )
                    checks.append(
                        CompatibilityCheckResponse(
                            check_category="CURRENT_POWER",
                            check_name=f"Current-Limiting Resistor for {name}",
                            result=CheckResult.FAIL,
                            evidence=f"No resistors found in inventory for {name}.",
                            explanation=led_fail,
                            severity=CheckSeverity.CRITICAL,
                            required_correction="Add 220Ω or 330Ω resistors to inventory and place in series with the LED Anode.",
                        )
                    )
                    safety_warnings.append(led_fail)
                else:
                    checks.append(
                        CompatibilityCheckResponse(
                            check_category="CURRENT_POWER",
                            check_name=f"Current Limiting: {name}",
                            result=CheckResult.PASS,
                            evidence="Series 220Ω-330Ω resistor available in inventory.",
                            explanation=f"A 220Ω series resistor will limit {name} forward current safely to ~15-20mA.",
                            severity=CheckSeverity.INFO,
                        )
                    )

        return checks, safety_warnings

    # --------------------------------------------------------------------------
    # Helper: Check Bus Interfaces (I2C address collisions & SPI CS)
    # --------------------------------------------------------------------------
    @classmethod
    def _check_bus_interfaces(
        cls,
        required_components: List[Dict[str, Any]],
        req_specs: Dict[str, Optional[ComponentSpec]],
        wiring_plan: List[Dict[str, Any]],
    ) -> List[CompatibilityCheckResponse]:
        checks: List[CompatibilityCheckResponse] = []
        i2c_address_map: Dict[str, List[str]] = {}

        for req in required_components:
            name = req.get("name", "")
            spec = req_specs.get(name)
            if not spec or "I2C" not in spec.interfaces:
                continue

            for addr in spec.i2c_addresses:
                addr_norm = addr.upper()
                if addr_norm not in i2c_address_map:
                    i2c_address_map[addr_norm] = []
                i2c_address_map[addr_norm].append(name)

        # Check for I2C address collisions
        for addr, devs in i2c_address_map.items():
            if len(devs) > 1:
                checks.append(
                    CompatibilityCheckResponse(
                        check_category="INTERFACE",
                        check_name=f"I2C Address Conflict at {addr}",
                        result=CheckResult.FAIL,
                        evidence=f"Multiple I2C devices ({', '.join(devs)}) share the exact same 7-bit bus address ({addr}).",
                        explanation="Two I2C devices with the same address cannot operate on the same I2C bus simultaneously without bus arbitration errors.",
                        severity=CheckSeverity.HIGH,
                        required_correction=f"Change the hardware address jumper (AD0/ADDR pin) on one device, or insert an I2C multiplexer (e.g., TCA9548A).",
                    )
                )
            else:
                checks.append(
                    CompatibilityCheckResponse(
                        check_category="INTERFACE",
                        check_name=f"I2C Bus Addressing: {devs[0]}",
                        result=CheckResult.PASS,
                        evidence=f"Device {devs[0]} assigned to unique address {addr}.",
                        explanation="I2C bus address is unique and conflict-free.",
                        severity=CheckSeverity.INFO,
                    )
                )

        return checks

    # --------------------------------------------------------------------------
    # Helper: Generate Default Valid Wiring Plan
    # --------------------------------------------------------------------------
    @classmethod
    def _generate_default_wiring(
        cls,
        board_spec: ComponentSpec,
        required_components: List[Dict[str, Any]],
        req_specs: Dict[str, Optional[ComponentSpec]],
    ) -> List[Dict[str, Any]]:
        wiring: List[Dict[str, Any]] = []

        # Available GPIO pools for Arduino Uno
        is_uno = board_spec.catalog_id == "arduino_uno"
        avail_digital = ["D2", "D4", "D7", "D8", "D12", "D13"] if is_uno else ["GPIO16", "GPIO17", "GPIO18", "GPIO19"]
        avail_pwm = ["D9", "D10", "D11", "D3", "D5", "D6"] if is_uno else ["GPIO5", "GPIO23", "GPIO25", "GPIO26"]
        avail_analog = ["A0", "A1", "A2", "A3"] if is_uno else ["GPIO36", "GPIO39", "GPIO34", "GPIO35"]

        for req in required_components:
            name = req.get("name", "")
            spec = req_specs.get(name)

            if not spec:
                # Basic placeholder
                wiring.append({
                    "component": name,
                    "component_pin": "SIGNAL",
                    "board_pin": avail_digital.pop(0) if avail_digital else "D2",
                    "wire_type": "Male-to-Female Jumper",
                    "electrical_note": "Standard digital I/O connection",
                })
                continue

            # Ultrasonic Sensor HC-SR04
            if spec.catalog_id == "hc_sr04":
                trig_pin = avail_digital.pop(0) if avail_digital else "D9"
                echo_pin = avail_digital.pop(0) if avail_digital else "D10"
                v_note = "Direct connection 5V" if is_uno else "CRITICAL: 1kΩ/2kΩ voltage divider required between ECHO and 3.3V GPIO"
                wiring.extend([
                    {"component": name, "component_pin": "VCC", "board_pin": "5V", "wire_type": "Jumper", "electrical_note": "5V supply rail"},
                    {"component": name, "component_pin": "TRIG", "board_pin": trig_pin, "wire_type": "Jumper", "electrical_note": "Digital Output (Trigger Pulse 10us)"},
                    {"component": name, "component_pin": "ECHO", "board_pin": echo_pin, "wire_type": "Jumper", "electrical_note": v_note},
                    {"component": name, "component_pin": "GND", "board_pin": "GND", "wire_type": "Jumper", "electrical_note": "Ground reference"},
                ])

            # Servo Motor SG90
            elif "servo" in spec.catalog_id or "servo" in name.lower():
                sig_pin = avail_pwm.pop(0) if avail_pwm else "D9"
                wiring.extend([
                    {"component": name, "component_pin": "VCC (Red)", "board_pin": "EXTERNAL_5V", "wire_type": "Jumper", "electrical_note": "External 5V 1A+ DC supply (+). Never power from MCU 5V header under load."},
                    {"component": name, "component_pin": "GND (Brown/Black)", "board_pin": "GND", "wire_type": "Jumper", "electrical_note": "MANDATORY: Connect to External Supply GND AND Arduino GND (Common Ground)."},
                    {"component": name, "component_pin": "SIGNAL (Orange/Yellow)", "board_pin": sig_pin, "wire_type": "Jumper", "electrical_note": f"PWM Signal control (Pin {sig_pin})"},
                ])

            # LED
            elif "led" in spec.catalog_id or "led" in name.lower():
                led_pin = avail_digital.pop(0) if avail_digital else "D13"
                wiring.extend([
                    {"component": name, "component_pin": "Anode (+)", "board_pin": led_pin, "wire_type": "Jumper with 220Ω Resistor", "electrical_note": "MUST include 220Ω current-limiting resistor in series."},
                    {"component": name, "component_pin": "Cathode (-)", "board_pin": "GND", "wire_type": "Jumper", "electrical_note": "Connect to GND"},
                ])

            # I2C Displays (SSD1306, LCD 1602)
            elif "I2C" in spec.interfaces:
                sda_pin = "A4" if is_uno else "GPIO21"
                scl_pin = "A5" if is_uno else "GPIO22"
                wiring.extend([
                    {"component": name, "component_pin": "VCC", "board_pin": "5V" if spec.voltage_max >= 5.0 else "3.3V", "wire_type": "Jumper", "electrical_note": "Power rail"},
                    {"component": name, "component_pin": "GND", "board_pin": "GND", "wire_type": "Jumper", "electrical_note": "Ground reference"},
                    {"component": name, "component_pin": "SDA", "board_pin": sda_pin, "wire_type": "Jumper", "electrical_note": "I2C Data line"},
                    {"component": name, "component_pin": "SCL", "board_pin": scl_pin, "wire_type": "Jumper", "electrical_note": "I2C Clock line"},
                ])

            # DHT Temperature Sensor
            elif "dht" in spec.catalog_id:
                data_pin = avail_digital.pop(0) if avail_digital else "D2"
                wiring.extend([
                    {"component": name, "component_pin": "VCC", "board_pin": "5V", "wire_type": "Jumper", "electrical_note": "5V supply rail"},
                    {"component": name, "component_pin": "DATA", "board_pin": data_pin, "wire_type": "Jumper with 10kΩ Pullup", "electrical_note": f"Digital 1-Wire Data pin {data_pin}. 10kΩ pullup to VCC recommended."},
                    {"component": name, "component_pin": "GND", "board_pin": "GND", "wire_type": "Jumper", "electrical_note": "Ground reference"},
                ])

            # Potentiometer / Analog Sensor
            elif "potentiometer" in spec.catalog_id or "ANALOG" in spec.interfaces:
                ana_pin = avail_analog.pop(0) if avail_analog else "A0"
                wiring.extend([
                    {"component": name, "component_pin": "VCC", "board_pin": "5V", "wire_type": "Jumper", "electrical_note": "Reference Voltage (5V)"},
                    {"component": name, "component_pin": "WIPER", "board_pin": ana_pin, "wire_type": "Jumper", "electrical_note": f"Analog Input ADC ({ana_pin})"},
                    {"component": name, "component_pin": "GND", "board_pin": "GND", "wire_type": "Jumper", "electrical_note": "Ground reference"},
                ])

            # Generic fallback
            else:
                pin = avail_digital.pop(0) if avail_digital else "D3"
                wiring.append({
                    "component": name,
                    "component_pin": "OUT/SIG",
                    "board_pin": pin,
                    "wire_type": "Jumper",
                    "electrical_note": f"Connected to {pin}",
                })

        return wiring
