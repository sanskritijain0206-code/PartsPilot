from pathlib import Path
import pytest
from app.services.bom_parser import BOMParser, ParsedBOMItem
from app.agents.nodes.bom_verifier import verify_bom_component, make_bom_verifier_node
from app.agents.state import ReviewAgentState
from app.schemas.agent import BOMVerificationStatus


def test_bom_parser_csv():
    csv_content = """Designator,Part Number,Description,Quantity
U1,ATmega328P,Microcontroller 16MHz,1
U2,BMP280,Barometric Pressure Sensor,1
R1,10k,Pullup Resistor,2
D1,Red LED,5mm LED Indicator,1
"""
    items = BOMParser.parse_csv(csv_content, source_name="test_bom.csv")
    assert len(items) == 4
    
    # Check categorization
    bmp = next(i for i in items if "BMP280" in (i.part_number or i.name))
    assert bmp.category == "sensor"


def test_bom_parser_json():
    json_content = """[
      {"name": "ESP32-WROOM-32", "designator": "U1", "quantity": 1, "description": "WiFi BLE MCU module"},
      {"name": "SSD1306 OLED", "designator": "DISP1", "quantity": 1, "description": "128x64 I2C Display"}
    ]"""
    items = BOMParser.parse_json(json_content, source_name="bom.json")
    assert len(items) == 2
    assert items[0].category == "microcontroller"
    assert items[1].category == "display"


def test_bom_parser_markdown():
    md_content = """# Hardware Setup
| Component | Designator | Qty | Notes |
| --- | --- | --- | --- |
| Arduino Uno | U1 | 1 | Microcontroller |
| DHT22 | S1 | 1 | Temperature humidity sensor |
| SG90 Servo | M1 | 2 | Mini servo motor |
"""
    items = BOMParser.parse_markdown_tables(md_content, source_name="README.md")
    assert len(items) >= 2
    dht = next(i for i in items if "DHT22" in i.name)
    assert dht.category == "sensor"


def test_verify_bom_detects_mismatch_and_unused():
    code_files = {
        "src/main.cpp": [
            "#include <Arduino.h>",
            "#include <Servo.h>",
            "#define SERVO_PIN 9",
            "Servo myServo;",
            "void setup() {",
            "    myServo.attach(SERVO_PIN);",
            "}",
            "void loop() {}",
        ]
    }

    # 1. Servo item: BOM specifies pin 5, but code attaches to pin 9 -> MISMATCHED
    servo_item = ParsedBOMItem(
        name="SG90 Servo",
        part_number="SG90",
        designator="M1",
        description="Micro servo connected to pin 5",
        category="actuator",
        raw_source="BOM.csv",
    )
    v_servo = verify_bom_component(servo_item, code_files)
    assert v_servo.status == BOMVerificationStatus.MISMATCHED

    # 2. BMP280 is completely absent from code -> NOT_FOUND
    bmp_item = ParsedBOMItem(
        name="BMP280 Sensor",
        part_number="BMP280",
        designator="U2",
        description="Barometric sensor on I2C",
        category="sensor",
        raw_source="BOM.csv",
    )
    v_bmp = verify_bom_component(bmp_item, code_files)
    assert v_bmp.status == BOMVerificationStatus.NOT_FOUND

    # 3. Passive resistor -> NEEDS_MANUAL_VERIFICATION
    r_item = ParsedBOMItem(
        name="10k Resistor",
        part_number="CF1/4W",
        designator="R1",
        description="10k pullup resistor",
        category="passive",
        raw_source="BOM.csv",
    )
    v_r = verify_bom_component(r_item, code_files)
    assert v_r.status == BOMVerificationStatus.NEEDS_MANUAL_VERIFICATION

