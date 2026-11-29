import logging
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from app.agents.security import read_safe_text
from app.agents.state import ReviewAgentState
from app.config import settings
from app.schemas.agent import (
    BOMVerificationItem,
    BOMVerificationStatus,
    BOMVerificationSummary,
    NodeExecutionTrace,
)
from app.services.bom_parser import BOMParser, ParsedBOMItem

logger = logging.getLogger("partspilot.agents.bom_verifier")

# Hardware keywords mapped to common C++/Python drivers/libraries
DRIVER_LIBRARY_MAP: Dict[str, List[str]] = {
    "bmp280": ["Adafruit_BMP280", "Adafruit_BME280", "BMP280", "BME280", "bmp280", "bme280"],
    "bme280": ["Adafruit_BME280", "BME280", "bme280"],
    "dht11": ["DHT", "dht", "DHT11", "Adafruit_Sensor"],
    "dht22": ["DHT", "dht", "DHT22", "Adafruit_Sensor"],
    "l298n": ["MOTOR", "L298N", "motor", "pwm", "analogWrite", "MOTOR_PWM"],
    "mpu6050": ["MPU6050", "Adafruit_MPU6050", "I2Cdev", "Wire"],
    "ssd1306": ["Adafruit_SSD1306", "U8g2lib", "SSD1306"],
    "servo": ["Servo", "servo", "ESP32Servo"],
    "hcsr04": ["HCSR04", "NewPing", "ultrasonic", "pulseIn"],
}


def _load_searchable_code(repo_root: Path, file_paths: List[str]) -> Dict[str, List[str]]:
    code_files: Dict[str, List[str]] = {}
    for rel_path in file_paths:
        text = read_safe_text(repo_root, rel_path, max_size_bytes=settings.AGENT_MAX_FILE_SIZE_BYTES)
        if text is not None:
            code_files[rel_path] = text.splitlines()
    return code_files


def verify_bom_component(
    item: ParsedBOMItem,
    code_files: Dict[str, List[str]],
) -> BOMVerificationItem:
    """
    Cross-references a single BOM item against source code references,
    library imports, and pin configurations.
    """
    comp_lower = item.name.lower()
    pn_lower = (item.part_number or "").lower()
    desc_lower = (item.description or "").lower()

    # Passives and mechanical components that cannot be proven via firmware alone
    if item.category in ("passive", "chassis", "connector") or any(
        k in comp_lower or k in desc_lower
        for k in ["resistor", "capacitor", "breadboard", "jumper", "battery", "chassis", "screw", "nut", "wire", "switch", "potentiometer"]
    ):
        return BOMVerificationItem(
            component_name=item.name,
            part_number=item.part_number,
            designator=item.designator,
            quantity=item.quantity,
            category=item.category,
            status=BOMVerificationStatus.NEEDS_MANUAL_VERIFICATION,
            explanation=(
                f"Passive/structural component '{item.name}' cannot be verified from firmware code alone; "
                "requires manual schematic and assembly inspection."
            ),
            raw_source=item.raw_source,
        )

    # Search tokens for this component
    search_tokens: Set[str] = set()
    for token in re.findall(r"\b[A-Za-z0-9_]{3,}\b", f"{item.name} {item.part_number or ''}"):
        low = token.lower()
        if low not in ["dual", "bridge", "module", "board", "sensor", "digital", "analog", "shield", "controller"]:
            search_tokens.add(low)

    # Check known driver libraries
    known_drivers: List[str] = []
    for key, drivers in DRIVER_LIBRARY_MAP.items():
        if key in comp_lower or key in pn_lower:
            known_drivers.extend(drivers)

    code_references: List[Dict[str, Any]] = []
    found_pins: List[Tuple[str, str, int]] = []  # (pin, file_path, line_no)

    pin_pattern = re.compile(
        r"(?:#define\s+\w*PIN\w*\s+(\d+)|(?:const\s+int|int)\s+\w*pin\w*\s*=\s*(\d+)|\bpinMode\s*\(\s*(\d+)|\banalogWrite\s*\(\s*(\d+)|\bdigitalWrite\s*\(\s*(\d+))",
        re.I,
    )

    for rel_path, lines in code_files.items():
        for line_no, line in enumerate(lines, start=1):
            stripped = line.strip()
            if not stripped:
                continue

            # Check search tokens
            matched_terms = [t for t in search_tokens if re.search(rf"\b{re.escape(t)}\b", stripped, re.I)]
            matched_drivers = [d for d in known_drivers if d.lower() in stripped.lower()]

            if matched_terms or matched_drivers:
                code_references.append(
                    {
                        "file_path": rel_path,
                        "line_number": line_no,
                        "line": stripped,
                        "matched": matched_terms + matched_drivers,
                    }
                )

            # Extract pin declarations if component relates to motors, drivers, or LEDs
            if item.category in ("motor_driver", "actuator") or "motor" in comp_lower or "pwm" in comp_lower:
                m = pin_pattern.search(line)
                if m:
                    p = next((g for g in m.groups() if g is not None), None)
                    if p:
                        found_pins.append((p, rel_path, line_no))

    # Evaluate Pin Mismatch against designator or BOM description
    claimed_pin: Optional[str] = None
    if item.designator and re.search(r"\b(?:d|pin|gpio)?(\d+)\b", item.designator, re.I):
        m = re.search(r"\b(?:d|pin|gpio)?(\d+)\b", item.designator, re.I)
        if m:
            claimed_pin = m.group(1)
    elif item.description and re.search(r"\bpin\s*[dD]?(\d+)\b|\bD(\d+)\b", item.description, re.I):
        m = re.search(r"\bpin\s*[dD]?(\d+)\b|\bD(\d+)\b", item.description, re.I)
        if m:
            claimed_pin = m.group(1) or m.group(2)

    if claimed_pin and found_pins:
        actual_pin, pin_file, pin_line = found_pins[0]
        if actual_pin != claimed_pin:
            return BOMVerificationItem(
                component_name=item.name,
                part_number=item.part_number,
                designator=item.designator,
                quantity=item.quantity,
                category=item.category,
                status=BOMVerificationStatus.MISMATCHED,
                pin_assignment=f"BOM claims Pin {claimed_pin}, code binds Pin {actual_pin}",
                code_references=code_references,
                explanation=(
                    f"Pin mismatch for '{item.name}': BOM/designator states Pin {claimed_pin}, "
                    f"but source code declares Pin {actual_pin} at {pin_file}:{pin_line}."
                ),
                raw_source=item.raw_source,
            )

    # Verified if code references found
    if code_references:
        ref = code_references[0]
        pin_info = f"Pin {found_pins[0][0]}" if found_pins else None
        return BOMVerificationItem(
            component_name=item.name,
            part_number=item.part_number,
            designator=item.designator,
            quantity=item.quantity,
            category=item.category,
            status=BOMVerificationStatus.VERIFIED,
            pin_assignment=pin_info,
            code_references=code_references[:5],
            explanation=(
                f"Verified '{item.name}' usage in source code at {ref['file_path']}:{ref['line_number']} "
                f"(`{ref['line']}`)."
            ),
            raw_source=item.raw_source,
        )

    # Otherwise NOT_FOUND in source code
    return BOMVerificationItem(
        component_name=item.name,
        part_number=item.part_number,
        designator=item.designator,
        quantity=item.quantity,
        category=item.category,
        status=BOMVerificationStatus.NOT_FOUND,
        code_references=[],
        explanation=(
            f"Component '{item.name}' is listed in {item.raw_source}, but no relevant library import, "
            "driver initialization, or pin assignment was found in the analyzed source files."
        ),
        raw_source=item.raw_source,
    )


def make_bom_verifier_node():
    """Creates the LangGraph node callable for Agent 5: BOM Verification Agent."""

    def bom_verifier_node(state: ReviewAgentState) -> Dict:
        start = time.time()
        traces = list(state.traces)

        if state.fatal_error or state.inventory is None:
            return {"traces": traces}

        repo_root = Path(state.inventory.repo_root)
        bom_files = list(state.inventory.bom_files)

        # Also search README for Markdown tables if no standalone BOM file exists
        parsed_items: List[ParsedBOMItem] = []
        source_files: List[str] = []

        for bfile in bom_files:
            p = repo_root / bfile
            items = BOMParser.parse_file(p, relative_name=bfile)
            if items:
                parsed_items.extend(items)
                source_files.append(bfile)

        # Check README.md if parsed_items is empty
        if not parsed_items and state.readme_text and state.readme_source_file:
            md_items = BOMParser.parse_markdown_tables(state.readme_text, source_name=state.readme_source_file)
            if md_items:
                parsed_items.extend(md_items)
                source_files.append(state.readme_source_file)

        if not parsed_items:
            duration_ms = int((time.time() - start) * 1000)
            summary = BOMVerificationSummary(
                total_components=0,
                verified_count=0,
                mismatched_count=0,
                not_found_count=0,
                needs_manual_count=0,
                items=[],
                source_files=[],
            )
            traces.append(
                NodeExecutionTrace(
                    node="bom_verifier",
                    status="SKIPPED",
                    duration_ms=duration_ms,
                    summary="No BOM files or hardware tables found in repository.",
                )
            )
            return {"bom_summary": summary, "traces": traces}

        # Load searchable source files
        searchable_paths = state.inventory.source_files + state.inventory.manifest_files
        code_files = _load_searchable_code(repo_root, searchable_paths)

        verified_items: List[BOMVerificationItem] = []
        for item in parsed_items:
            res = verify_bom_component(item, code_files)
            verified_items.append(res)

        verified_cnt = sum(1 for i in verified_items if i.status == BOMVerificationStatus.VERIFIED)
        mismatched_cnt = sum(1 for i in verified_items if i.status == BOMVerificationStatus.MISMATCHED)
        not_found_cnt = sum(1 for i in verified_items if i.status == BOMVerificationStatus.NOT_FOUND)
        needs_manual_cnt = sum(1 for i in verified_items if i.status == BOMVerificationStatus.NEEDS_MANUAL_VERIFICATION)

        summary_obj = BOMVerificationSummary(
            total_components=len(verified_items),
            verified_count=verified_cnt,
            mismatched_count=mismatched_cnt,
            not_found_count=not_found_cnt,
            needs_manual_count=needs_manual_cnt,
            items=verified_items,
            source_files=source_files,
        )

        duration_ms = int((time.time() - start) * 1000)
        trace_summary = (
            f"BOM Verification ({len(verified_items)} items): {verified_cnt} verified, "
            f"{mismatched_cnt} mismatched, {not_found_cnt} not found in code, {needs_manual_cnt} manual check."
        )
        traces.append(
            NodeExecutionTrace(
                node="bom_verifier",
                status="SUCCESS",
                duration_ms=duration_ms,
                summary=trace_summary,
            )
        )

        return {"bom_summary": summary_obj, "traces": traces}

    return bom_verifier_node
