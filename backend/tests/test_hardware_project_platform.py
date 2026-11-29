import pytest
from httpx import AsyncClient

from app.services.hardware_verifier import HardwareVerifier
from app.services.component_catalog import ComponentCatalogService, BUILTIN_COMPONENT_CATALOG
from app.agents.hardware_state import HardwareWorkflowState
from app.agents.project_graph import hardware_project_graph
from app.agents.build_repair_agent import BuildRepairAgent
from app.schemas.project import CheckResult, CheckSeverity, FeasibilityCategory


# ==============================================================================
# SCENARIO A: Basic Inventory Discovery & Verification
# ==============================================================================
def test_scenario_a_basic_inventory_discovery():
    """
    Scenario A: User has Arduino Uno, HC-SR04, Servo motor, External Power, Resistors, Jumper wires.
    Verifies that projects are discovered, compatibility is checked, and status is VERIFIED_FEASIBLE.
    """
    inventory = [
        {"component_name": "Arduino Uno R3", "category": "microcontroller", "quantity": 1},
        {"component_name": "HC-SR04 Ultrasonic Sensor", "category": "sensor", "quantity": 1},
        {"component_name": "SG90 Micro Servo", "category": "actuator", "quantity": 1},
        {"component_name": "External 5V Power Supply", "category": "power", "quantity": 1},
        {"component_name": "220 ohm Resistor", "category": "passive", "quantity": 5},
        {"component_name": "Jumper Wires", "category": "other", "quantity": 20},
    ]

    required = [
        {"name": "HC-SR04 Ultrasonic Sensor", "quantity": 1},
        {"name": "SG90 Micro Servo", "quantity": 1},
    ]

    report = HardwareVerifier.verify(
        target_board_name="Arduino Uno R3",
        required_components=required,
        inventory_items=inventory,
    )

    assert report.feasibility_category in [FeasibilityCategory.VERIFIED_FEASIBLE, FeasibilityCategory.CONDITIONALLY_FEASIBLE]
    assert report.ranking_score >= 80.0
    assert len(report.wiring_plan) > 0
    # Servo signal and HC-SR04 connections must be present
    comps_in_wiring = {w["component"] for w in report.wiring_plan}
    assert "HC-SR04 Ultrasonic Sensor" in comps_in_wiring
    assert "SG90 Micro Servo" in comps_in_wiring


# ==============================================================================
# SCENARIO B: Exclusive Pin Conflict
# ==============================================================================
def test_scenario_b_pin_conflict_detection():
    """
    Scenario B: Two components simultaneously claimed the same exclusive GPIO pin (D9).
    Verifier MUST detect the collision and report FAIL with severity CRITICAL.
    """
    inventory = [
        {"component_name": "Arduino Uno R3", "category": "microcontroller", "quantity": 1},
        {"component_name": "Digital Sensor Alpha", "category": "sensor", "quantity": 1},
        {"component_name": "Digital Sensor Beta", "category": "sensor", "quantity": 1},
    ]

    conflicting_wiring = [
        {"component": "Digital Sensor Alpha", "component_pin": "OUT", "board_pin": "D9"},
        {"component": "Digital Sensor Beta", "component_pin": "OUT", "board_pin": "D9"},
    ]

    report = HardwareVerifier.verify(
        target_board_name="Arduino Uno R3",
        required_components=[
            {"name": "Digital Sensor Alpha", "quantity": 1},
            {"name": "Digital Sensor Beta", "quantity": 1},
        ],
        inventory_items=inventory,
        candidate_wiring_plan=conflicting_wiring,
    )

    pin_conflicts = [
        c for c in report.checks
        if c.check_category == "PIN" and c.result == CheckResult.FAIL
    ]
    assert len(pin_conflicts) > 0, "Pin conflict on D9 was not detected!"
    assert any(c.severity == CheckSeverity.CRITICAL for c in pin_conflicts)
    assert report.feasibility_category == FeasibilityCategory.NOT_FEASIBLE


# ==============================================================================
# SCENARIO C: Voltage Incompatibility (5V Sensor into 3.3V Microcontroller)
# ==============================================================================
def test_scenario_c_voltage_incompatibility_detection():
    """
    Scenario C: HC-SR04 (5V logic) connected to ESP32 (3.3V logic ONLY, not 5V tolerant)
    without level shifter or voltage divider resistors in inventory.
    Verifier MUST detect critical overvoltage hazard and report FAIL.
    """
    inventory_without_shifter = [
        {"component_name": "ESP32 DevKit", "category": "microcontroller", "quantity": 1},
        {"component_name": "HC-SR04 Ultrasonic Sensor", "category": "sensor", "quantity": 1},
    ]

    report = HardwareVerifier.verify(
        target_board_name="ESP32 DevKit",
        required_components=[{"name": "HC-SR04 Ultrasonic Sensor", "quantity": 1}],
        inventory_items=inventory_without_shifter,
    )

    voltage_fails = [
        c for c in report.checks
        if c.check_category == "VOLTAGE" and c.result == CheckResult.FAIL
    ]
    assert len(voltage_fails) > 0, "5V logic to 3.3V MCU overvoltage hazard was not flagged as FAIL!"
    assert any(c.severity == CheckSeverity.CRITICAL for c in voltage_fails)
    assert any("overvoltage" in c.check_name.lower() or "voltage" in c.check_name.lower() for c in voltage_fails)


# ==============================================================================
# SCENARIO D: Missing Component from Inventory
# ==============================================================================
def test_scenario_d_missing_component():
    """
    Scenario D: Project requires multiple components that are not in the inventory.
    Verifier MUST report quantity failures and categorize as NOT_FEASIBLE.
    """
    inventory = [
        {"component_name": "Arduino Uno R3", "category": "microcontroller", "quantity": 1},
    ]

    required = [
        {"name": "HC-SR04 Ultrasonic Sensor", "quantity": 1},
        {"name": "SG90 Micro Servo", "quantity": 1},
        {"name": "SSD1306 OLED Display", "quantity": 1},
    ]

    report = HardwareVerifier.verify(
        target_board_name="Arduino Uno R3",
        required_components=required,
        inventory_items=inventory,
    )

    assert len(report.missing_components) >= 2
    assert report.feasibility_category == FeasibilityCategory.NOT_FEASIBLE
    assert report.ranking_score < 50.0


# ==============================================================================
# SCENARIO E: Embedded Compilation Success
# ==============================================================================
def test_scenario_e_embedded_compilation_success():
    """
    Scenario E: Valid Arduino C++ code compiles successfully in the sandbox environment.
    """
    valid_code = """
#include <Arduino.h>
#include <Servo.h>

const int PIN_SERVO = 9;
Servo scannerServo;

void setup() {
    Serial.begin(115200);
    scannerServo.attach(PIN_SERVO);
    scannerServo.write(90);
}

void loop() {
    scannerServo.write(0);
    delay(500);
    scannerServo.write(180);
    delay(500);
}
"""
    syntax_ok, err_msg = BuildRepairAgent._verify_syntax(valid_code)
    assert syntax_ok is True
    assert err_msg == ""


# ==============================================================================
# SCENARIO F: Compilation Failure and Bounded Repair Retry Loop
# ==============================================================================
def test_scenario_f_compilation_failure_and_repair_loop():
    """
    Scenario F: Code contains an intentional syntax error (missing semicolon).
    BuildRepairAgent detects error and engages repair logic within 3 bounded retries.
    """
    code_with_syntax_error = """
#include <Arduino.h>

void setup() {
    Serial.begin(115200) // Missing semicolon!
}

void loop() {
    delay(100);
}
"""
    syntax_ok, err = BuildRepairAgent._verify_syntax(code_with_syntax_error)
    assert syntax_ok is False
    assert "expected ';'" in err

    # Verify repair function fixes the statement
    repaired_code, fix_desc = BuildRepairAgent._repair_code(code_with_syntax_error, err, "")
    assert ";" in repaired_code
    repaired_ok, repaired_err = BuildRepairAgent._verify_syntax(repaired_code)
    assert repaired_ok is True


# ==============================================================================
# SCENARIO G: Unknown Component Specifications
# ==============================================================================
def test_scenario_g_unknown_component_spec():
    """
    Scenario G: User submits an unknown/custom component not in catalog.
    System marks spec_status as UNKNOWN rather than hallucinating or failing with an unhandled exception.
    """
    inventory = [
        {"component_name": "Arduino Uno R3", "category": "microcontroller", "quantity": 1},
        {"component_name": "CustomExperimentalSensor99X", "category": "sensor", "quantity": 1},
    ]

    report = HardwareVerifier.verify(
        target_board_name="Arduino Uno R3",
        required_components=[{"name": "CustomExperimentalSensor99X", "quantity": 1}],
        inventory_items=inventory,
    )

    unknown_checks = [c for c in report.checks if c.result == CheckResult.UNKNOWN]
    assert len(unknown_checks) > 0
    assert any("CustomExperimentalSensor99X" in c.check_name for c in unknown_checks)


# ==============================================================================
# SCENARIO H: Human Approval Checkpoint
# ==============================================================================
@pytest.mark.asyncio
async def test_scenario_h_human_approval_checkpoint(client: AsyncClient):
    """
    Scenario H: Verification reports start as unapproved.
    Only explicit human reviewer approval marks the project approved.
    """
    # 1. Add component to inventory
    await client.post("/api/v1/inventory", json={
        "component_name": "Arduino Uno R3",
        "category": "microcontroller",
        "quantity": 1
    })
    await client.post("/api/v1/inventory", json={
        "component_name": "SG90 Micro Servo",
        "category": "actuator",
        "quantity": 1
    })
    await client.post("/api/v1/inventory", json={
        "component_name": "External 5V Power Supply",
        "category": "power",
        "quantity": 1
    })

    # 2. Generate projects
    gen_res = await client.post("/api/v1/projects/generate", json={
        "target_board": "Arduino Uno R3",
        "max_candidates": 3,
    })
    assert gen_res.status_code == 200
    data = gen_res.json()
    assert len(data["projects"]) > 0

    project_id = data["projects"][0]["id"]
    assert data["projects"][0]["reviewer_approved"] is False

    # 3. Explicitly approve
    approve_res = await client.post(f"/api/v1/projects/{project_id}/approve", json={
        "approved": True,
        "notes": "Verified wiring and power supply requirements."
    })
    assert approve_res.status_code == 200
    approved_proj = approve_res.json()
    assert approved_proj["reviewer_approved"] is True
    assert approved_proj["reviewer_notes"] == "Verified wiring and power supply requirements."


# ==============================================================================
# SCENARIO I: One-Part-Away Mode
# ==============================================================================
def test_scenario_i_one_part_away_mode():
    """
    Scenario I: Candidate project needing exactly 1 missing component is correctly identified,
    segregated into One-Part-Away, and details populated with required specs and why needed.
    """
    inventory = [
        {"component_name": "Arduino Uno R3", "category": "microcontroller", "quantity": 1},
        {"component_name": "SG90 Micro Servo", "category": "actuator", "quantity": 1},
        {"component_name": "External 5V Power Supply", "category": "power", "quantity": 1},
        {"component_name": "Jumper Wires", "category": "other", "quantity": 10},
    ]

    # Needs 2 parts: SG90 (owned) and HC-SR04 (missing 1 part)
    required = [
        {"name": "SG90 Micro Servo", "quantity": 1},
        {"name": "HC-SR04 Ultrasonic Sensor", "quantity": 1},
    ]

    report = HardwareVerifier.verify(
        target_board_name="Arduino Uno R3",
        required_components=required,
        inventory_items=inventory,
    )

    assert report.is_one_part_away is True
    assert report.one_part_away_details is not None
    assert "HC-SR04" in report.one_part_away_details["missing_component"]
    assert report.one_part_away_details["category"] == "sensor"
    assert "why_needed" in report.one_part_away_details
    assert "required_specs" in report.one_part_away_details


# ==============================================================================
# REST API INTEGRATION TESTS: Inventory & Catalog
# ==============================================================================
@pytest.mark.asyncio
async def test_inventory_api_lifecycle(client: AsyncClient):
    """Tests creating, querying, updating, importing, and deleting inventory items."""
    # Create item
    res = await client.post("/api/v1/inventory", json={
        "component_name": "HC-SR04 Ultrasonic Sensor",
        "quantity": 2,
    })
    assert res.status_code == 201
    item = res.json()
    assert item["component_name"] == "HC-SR04 Ultrasonic Sensor"
    assert item["spec_status"] == "VERIFIED_DATASHEET"
    assert item["logic_voltage"] == 5.0
    item_id = item["id"]

    # List items
    res_list = await client.get("/api/v1/inventory")
    assert res_list.status_code == 200
    assert len(res_list.json()) >= 1

    # Update item
    res_up = await client.put(f"/api/v1/inventory/{item_id}", json={"quantity": 4})
    assert res_up.status_code == 200
    assert res_up.json()["quantity"] == 4

    # CSV import
    csv_payload = "component_name,quantity,category\nArduino Uno R3,1,microcontroller\nSG90 Servo,1,actuator"
    res_imp = await client.post("/api/v1/inventory/import", json={"raw_content": csv_payload})
    assert res_imp.status_code == 200
    assert res_imp.json()["imported_count"] == 2

    # Catalog lookup
    res_cat = await client.get("/api/v1/catalog/match/lookup?query=servo")
    assert res_cat.status_code == 200
    assert res_cat.json()["catalog_id"] == "sg90_servo"

    # Delete item
    res_del = await client.delete(f"/api/v1/inventory/{item_id}")
    assert res_del.status_code == 204


@pytest.mark.asyncio
async def test_project_report_generation_api(client: AsyncClient):
    """Tests generating a technical Markdown review report via API."""
    # Seed inventory
    await client.post("/api/v1/inventory", json={"component_name": "Arduino Uno R3", "quantity": 1})
    await client.post("/api/v1/inventory", json={"component_name": "SG90 Micro Servo", "quantity": 1})
    await client.post("/api/v1/inventory", json={"component_name": "External 5V Power Supply", "quantity": 1})

    # Generate
    res_gen = await client.post("/api/v1/projects/generate", json={"target_board": "Arduino Uno R3"})
    assert res_gen.status_code == 200
    projects = res_gen.json()["projects"]
    assert len(projects) > 0
    p_id = projects[0]["id"]

    # Fetch report
    res_rep = await client.get(f"/api/v1/projects/{p_id}/report")
    assert res_rep.status_code == 200
    rep_data = res_rep.json()
    assert "markdown_report" in rep_data
    assert "# PartsPilot Project Report:" in rep_data["markdown_report"]
    assert "Verified Hardware Connection & Wiring Table" in rep_data["markdown_report"]
