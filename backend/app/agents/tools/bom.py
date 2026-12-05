"""
Bill of materials (BOM) parsing and BOM-vs-code comparison.

The comparison runs in both directions:
  * BOM -> code: every listed part should be used somewhere (driver library, header, pins, board config)
  * code -> BOM: every part the code drives (detected from libraries/headers) should be listed in the BOM
It also checks documented pins against the pins the firmware actually configures.
"""

import csv
import io
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.agents.llm import LLMClient
from app.agents.tools.repo import iter_files, read_text, search_code

FIRMWARE_EXT = {".ino", ".c", ".cpp", ".cc", ".h", ".hpp", ".py", ".js", ".ts", ".ini"}


@dataclass
class CatalogPart:
    key: str
    label: str
    aliases: List[str]  # regexes matched against BOM text
    signatures: List[str]  # regexes matched against source code
    pin_keywords: List[str] = field(default_factory=list)
    kind: str = "module"  # module | board | generic


# Common maker/hobby parts. Signatures are libraries, headers or class names a firmware would use.
CATALOG: List[CatalogPart] = [
    CatalogPart("bmp280", "BMP280 pressure sensor", [r"bmp\s*-?280"], [r"bmp280", r"BMx280"]),
    CatalogPart("bme280", "BME280 environment sensor", [r"bme\s*-?280"], [r"bme280", r"BMx280"]),
    CatalogPart("bmp180", "BMP180 pressure sensor", [r"bmp\s*-?180|bmp085"], [r"bmp180", r"bmp085"]),
    CatalogPart("dht", "DHT temperature/humidity sensor", [r"\bdht\s*-?(11|22)\b|am2302"], [r"\bDHT\.h\b", r"\bDHT\s*\(", r"DHTesp", r"\bdht\b", r"adafruit_dht"], ["dht"]),
    CatalogPart("ds18b20", "DS18B20 temperature sensor", [r"ds18b20"], [r"DallasTemperature", r"OneWire", r"ds18x20"], ["onewire", "temp"]),
    CatalogPart("mpu6050", "MPU6050 IMU", [r"mpu\s*-?6050|gy-521"], [r"mpu6050", r"MPU6050", r"\b0x68\b"]),
    CatalogPart("hcsr04", "HC-SR04 ultrasonic sensor", [r"hc\s*-?sr04|ultrasonic"], [r"NewPing", r"pulseIn\s*\(", r"\btrig", r"\becho", r"hcsr04", r"DistanceSensor"], ["trig", "echo", "ultra", "sonar"]),
    CatalogPart("pir", "PIR motion sensor", [r"\bpir\b|hc\s*-?sr501"], [r"\bpir", r"motion"], ["pir", "motion"]),
    CatalogPart("servo", "Servo motor", [r"servo|sg\s*-?90|mg\s*-?996"], [r"\bServo\.h\b", r"\bServo\b", r"ESP32Servo", r"servo"], ["servo"]),
    CatalogPart("l298n", "L298N motor driver", [r"l298n?"], [r"\bIN[1-4]\b", r"\bEN[AB]\b", r"motor", r"L298"], ["motor", "pwm", "ena", "enb", "in1", "in2", "in3", "in4", "speed"]),
    CatalogPart("l293d", "L293D motor driver", [r"l293d?"], [r"AFMotor", r"motor", r"L293"], ["motor", "pwm", "speed"]),
    CatalogPart("a4988", "A4988/DRV8825 stepper driver", [r"a4988|drv8825"], [r"AccelStepper", r"\bstep", r"\bdir\b|DIR_PIN"], ["step", "dir"]),
    CatalogPart("stepper", "Stepper motor (28BYJ-48/ULN2003)", [r"28byj|uln2003|stepper"], [r"Stepper\.h", r"AccelStepper", r"stepper"], ["step", "stepper"]),
    CatalogPart("ssd1306", "SSD1306 OLED display", [r"ssd1306|oled"], [r"SSD1306", r"U8g2", r"U8x8", r"oled"]),
    CatalogPart("lcd1602", "16x2 character LCD", [r"lcd\s*(1602|16x2|2004|20x4)|character lcd|i2c lcd|\blcd\b"], [r"LiquidCrystal", r"\blcd\b"]),
    CatalogPart("tft", "TFT display", [r"\btft\b|ili9341|st7735|st7789"], [r"TFT_eSPI", r"ILI9341", r"ST7735", r"ST7789", r"\btft\b"]),
    CatalogPart("neopixel", "WS2812 / NeoPixel LEDs", [r"ws2812|neopixel|sk6812"], [r"Adafruit_NeoPixel", r"FastLED", r"neopixel"]),
    CatalogPart("rc522", "RC522 RFID reader", [r"rc522|rfid"], [r"MFRC522", r"rfid"]),
    CatalogPart("ir", "IR receiver/remote", [r"\bir\b.*(receiver|remote)|vs1838|tsop"], [r"IRremote", r"IRrecv", r"irremote"]),
    CatalogPart("hc05", "HC-05/HC-06 Bluetooth module", [r"hc\s*-?0[56]|bluetooth module"], [r"SoftwareSerial", r"BluetoothSerial", r"\bbt\b|bluetooth"]),
    CatalogPart("gps", "GPS module (NEO-6M)", [r"neo\s*-?6m|gps"], [r"TinyGPS", r"gps"]),
    CatalogPart("sdcard", "microSD card module", [r"micro\s*sd|sd card"], [r"\bSD\.h\b", r"SdFat", r"\bSD\.begin"]),
    CatalogPart("rtc", "RTC module (DS3231/DS1307)", [r"ds3231|ds1307|\brtc\b"], [r"RTClib", r"DS3231", r"DS1307", r"\brtc\b"]),
    CatalogPart("relay", "Relay module", [r"relay"], [r"relay"], ["relay"]),
    CatalogPart("buzzer", "Buzzer", [r"buzzer|piezo"], [r"tone\s*\(", r"buzzer"], ["buzz", "tone"]),
    CatalogPart("mq", "MQ gas sensor", [r"\bmq\s*-?\d+"], [r"\bMQ\d*", r"gas"], ["gas", "mq"]),
    CatalogPart("soil", "Soil moisture sensor", [r"soil"], [r"soil", r"moisture"], ["soil", "moist"]),
    CatalogPart("ldr", "LDR / photoresistor", [r"\bldr\b|photoresistor|light sensor"], [r"\bldr\b", r"light"], ["ldr", "light"]),
    CatalogPart("hx711", "HX711 load cell amplifier", [r"hx711|load cell"], [r"HX711"]),
    CatalogPart("max30102", "MAX30102 pulse oximeter", [r"max3010[02]"], [r"MAX3010", r"max30102"]),
    CatalogPart("ina219", "INA219 current sensor", [r"ina219"], [r"INA219"]),
    CatalogPart("pca9685", "PCA9685 PWM driver", [r"pca9685"], [r"PCA9685", r"PWMServoDriver"]),
    CatalogPart("nrf24", "nRF24L01 radio", [r"nrf24"], [r"RF24", r"nrf24"]),
    CatalogPart("lora", "LoRa module (SX127x)", [r"lora|sx127\d|rfm9\d"], [r"LoRa\.h", r"\bLoRa\b", r"RadioLib"]),
    # Boards: verified against platformio.ini / build config rather than code
    CatalogPart("uno", "Arduino Uno", [r"arduino\s*uno|atmega\s*328"], [r"board\s*=\s*uno\b", r"arduino:avr:uno"], kind="board"),
    CatalogPart("nano", "Arduino Nano", [r"arduino\s*nano(?!\s*(33|every|esp32))"], [r"board\s*=\s*nano", r"arduino:avr:nano"], kind="board"),
    CatalogPart("mega", "Arduino Mega", [r"arduino\s*mega|atmega\s*2560"], [r"board\s*=\s*mega", r"arduino:avr:mega"], kind="board"),
    CatalogPart("esp32", "ESP32 board", [r"esp\s*-?32"], [r"board\s*=\s*\S*esp32", r"esp32:esp32", r"WiFi\.h", r"esp32", r"\bmachine\b"], kind="board"),
    CatalogPart("esp8266", "ESP8266 board", [r"esp\s*-?8266|nodemcu|wemos"], [r"board\s*=\s*\S*(esp8266|nodemcu|d1)", r"ESP8266WiFi", r"esp8266"], kind="board"),
    CatalogPart("pico", "Raspberry Pi Pico", [r"\bpico\b|rp2040"], [r"board\s*=\s*pico", r"rp2040", r"\bmachine\b"], kind="board"),
]

# Parts that are not driven by code in a checkable way
PASSIVE_RE = re.compile(
    r"resistor|capacitor|breadboard|jumper|wire|cable|battery|chassis|wheel|screw|nut|bolt|header|pcb|"
    r"enclosure|case|switch|button|potentiometer|diode|transistor|led\b|leds\b|connector|holder|terminal|"
    r"power supply|adapter|regulator|usb|standoff|tape|glue|solder|caster|bracket|mount|heatsink|fuse|"
    r"magnets?\b|bearing|spring|washer|spacer|insert|shaft|knob|cap\b|gasket|o-ring|rubber|foam|felt|sticker|"
    r"filament|3d[- ]?print|acrylic|hinge|velcro|zip tie|heat shrink",
    re.I,
)
GENERIC_LIBS = {"arduino.h", "wire.h", "spi.h", "softwareserial.h", "eeprom.h", "math.h", "stdio.h", "stdlib.h",
                "string.h", "stdint.h", "avr/io.h", "avr/interrupt.h", "util/delay.h", "freertos/freertos.h"}


@dataclass
class BOMItem:
    name: str
    part_number: Optional[str] = None
    designator: Optional[str] = None
    quantity: Optional[int] = 1
    pin: Optional[str] = None
    source: str = ""  # file the item came from
    raw: str = ""


@dataclass
class PinAssignment:
    name: str
    value: str
    file: str
    line: int
    text: str


@dataclass
class CodeUsage:
    includes: List[Dict[str, Any]] = field(default_factory=list)  # {lib, file, line}
    pins: List[PinAssignment] = field(default_factory=list)
    board_config: List[Dict[str, Any]] = field(default_factory=list)
    files_scanned: int = 0


# --------------------------------------------------------------------------- BOM parsing


def _norm_header(h: str) -> str:
    return re.sub(r"[^a-z]", "", (h or "").lower())


def _pick(row: Dict[str, str], *candidates: str) -> Optional[str]:
    """Returns the first non-empty value whose column matches a candidate (candidates in priority order)."""
    normalized = {_norm_header(k): v for k, v in row.items() if k is not None}
    for exact in (True, False):
        for c in candidates:
            for key, value in normalized.items():
                if (key == c) if exact else key.startswith(c):
                    if value is not None and str(value).strip():
                        return str(value).strip()
    return None


PIN_RE = re.compile(r"\b(?:pin\s*#?\s*|gpio\s*|d)(\d{1,2})\b|\b(A\d{1,2})\b", re.I)


def normalize_pin(value: str) -> Optional[str]:
    value = (value or "").strip()
    m = re.fullmatch(r"(?:D|GPIO|PIN|P)?\s*(\d{1,2})", value, re.I)
    if m:
        return str(int(m.group(1)))
    m = re.fullmatch(r"A(\d{1,2})", value, re.I)
    if m:
        return f"A{int(m.group(1))}"
    return None


def _pin_from_text(text: str) -> Optional[str]:
    m = PIN_RE.search(text or "")
    if not m:
        return None
    return str(int(m.group(1))) if m.group(1) else m.group(2).upper()


def _rows_to_items(rows: List[Dict[str, str]], source: str) -> List[BOMItem]:
    items = []
    for row in rows:
        name = _pick(row, "description", "component", "name", "module", "part", "item", "value")
        part_number = _pick(row, "partnumber", "partno", "mpn", "model", "part")
        if name and name.isdigit():  # "Item" column holding a row number
            name = None
        if not name and not part_number:
            continue
        qty_raw = _pick(row, "quantity", "qty", "count")
        try:
            qty = int(float(qty_raw)) if qty_raw else 1
        except ValueError:
            qty = 1
        pin_raw = _pick(row, "pin", "pins", "gpio", "connection", "wiring")
        notes = _pick(row, "notes", "note", "comment", "remarks") or ""
        pin = normalize_pin(pin_raw) if pin_raw else None
        pin = pin or (_pin_from_text(pin_raw) if pin_raw else None) or _pin_from_text(notes)
        items.append(
            BOMItem(
                name=(name or part_number or "")[:256],
                part_number=part_number if part_number and part_number != name else part_number,
                designator=_pick(row, "designator", "ref", "reference", "refdes"),
                quantity=qty,
                pin=pin,
                source=source,
                raw=" ".join(str(v) for v in row.values() if v)[:300],
            )
        )
    return items


def _parse_markdown_table(text: str) -> List[Dict[str, str]]:
    rows: List[Dict[str, str]] = []
    headers: Optional[List[str]] = None
    for line in text.splitlines():
        if not line.strip().startswith("|"):
            if headers and rows:
                break
            headers = None if not rows else headers
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if headers is None:
            headers = cells
        elif all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
            continue
        else:
            rows.append(dict(zip(headers, cells)))
    return rows


def parse_bom_file(path: Path, root: Path) -> Tuple[List[BOMItem], Optional[str]]:
    """Returns (items, error). An error means the BOM exists but couldn't be read."""
    rel = path.relative_to(root.resolve()).as_posix() if path.is_absolute() else str(path)
    if path.suffix.lower() == ".xlsx":
        try:
            import openpyxl  # optional dependency
        except ImportError:
            return [], f"{rel} is an Excel file; export it as CSV so it can be checked."
        try:
            wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
            ws = wb.active
            values = list(ws.iter_rows(values_only=True))
            if not values:
                return [], f"{rel} is empty."
            headers = [str(h or "") for h in values[0]]
            rows = [{headers[i]: str(v or "") for i, v in enumerate(r) if i < len(headers)} for r in values[1:]]
            return _rows_to_items(rows, rel), None
        except Exception as e:
            return [], f"{rel} could not be opened: {e}"

    text = read_text(path)
    if text is None:
        return [], f"{rel} is not a readable text file."
    if not text.strip():
        return [], f"{rel} is empty."

    suffix = path.suffix.lower()
    try:
        if suffix in {".csv", ".tsv", ".txt"} and ("," in text or "\t" in text or ";" in text):
            sample = text[:4096]
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",\t;")
            except csv.Error:
                dialect = csv.excel_tab if suffix == ".tsv" else csv.excel
            rows = list(csv.DictReader(io.StringIO(text), dialect=dialect))
            items = _rows_to_items(rows, rel)
            if items:
                return items, None
        if suffix == ".json":
            data = json.loads(text)
            rows = data if isinstance(data, list) else data.get("parts") or data.get("components") or data.get("bom") or []
            items = _rows_to_items([r for r in rows if isinstance(r, dict)], rel)
            return items, None if items else f"{rel} has no parts in a format PartsPilot understands."
        if "|" in text:
            items = _rows_to_items(_parse_markdown_table(text), rel)
            if items:
                return items, None
        # Plain list fallback: one part per bullet/line
        items = []
        for line in text.splitlines():
            line = re.sub(r"^\s*([-*+]|\d+[.)])\s+", "", line).strip()
            if line and not line.startswith("#") and len(line) < 200:
                qty = re.match(r"^(\d+)\s*x\s+(.*)", line, re.I)
                items.append(BOMItem(name=qty.group(2) if qty else line, quantity=int(qty.group(1)) if qty else 1,
                                     pin=_pin_from_text(line), source=rel, raw=line))
        if items:
            return items, None
        return [], f"{rel} has no parts in a format PartsPilot understands."
    except (csv.Error, json.JSONDecodeError, UnicodeError) as e:
        return [], f"{rel} could not be parsed: {e}"


def readme_bom(readme_text: str, source: str = "README") -> List[BOMItem]:
    """Extracts a parts list from README sections such as 'Hardware' or 'Components'."""
    items: List[BOMItem] = []
    capture = False
    section_lines: List[str] = []
    for line in readme_text.splitlines():
        heading = re.match(r"^\s{0,3}#{1,6}\s+(.*)", line)
        if heading:
            if capture:
                break
            capture = bool(re.search(r"hardware|components|parts( list)?|bill of materials|\bbom\b|materials", heading.group(1), re.I))
            continue
        if capture:
            section_lines.append(line)
    if not section_lines:
        return items
    block = "\n".join(section_lines)
    if "|" in block:
        items = _rows_to_items(_parse_markdown_table(block), source)
    if not items:
        for line in section_lines:
            m = re.match(r"^\s*([-*+]|\d+[.)])\s+(.*)", line)
            if m:
                text = re.sub(r"[*_`]", "", m.group(2)).strip()
                qty = re.match(r"^(\d+)\s*x\s+(.*)", text, re.I)
                items.append(BOMItem(name=qty.group(2) if qty else text, quantity=int(qty.group(1)) if qty else 1,
                                     pin=_pin_from_text(text), source=source, raw=text))
    return items


def readme_pin_notes(readme_text: str) -> List[Tuple[str, str]]:
    """Finds statements like 'Motor PWM on pin 9' in the README -> [(line, pin)]."""
    notes = []
    for line in readme_text.splitlines():
        if re.search(r"\bpin\b|\bgpio\b|\bD\d", line, re.I):
            pin = _pin_from_text(line)
            if pin:
                notes.append((re.sub(r"[*_`|#-]", " ", line).strip()[:200], pin))
    return notes


# --------------------------------------------------------------------------- code analysis

INCLUDE_RE = re.compile(r'^\s*#\s*include\s*[<"]([^>"]+)[>"]')
PY_IMPORT_RE = re.compile(r"^\s*(?:from\s+([\w.]+)\s+import|import\s+([\w.]+))")
PIN_DEFINE_RE = re.compile(
    r"^\s*(?:#\s*define\s+(?P<n1>\w+)\s+\(?(?P<v1>A?\d{1,2})\)?\b"
    r"|(?:(?:static\s+)?(?:const(?:expr)?\s+)?(?:int|uint8_t|byte|uint16_t|unsigned\s+int|short|gpio_num_t)\s+)(?P<n2>\w+)\s*=\s*(?:GPIO_NUM_)?(?P<v2>A?\d{1,2})\s*;"
    r"|(?P<n3>[A-Za-z_]\w*)\s*=\s*(?:machine\.)?Pin\(\s*(?P<v3>\d{1,2}))"
)
PIN_CALL_RE = re.compile(r"\b(pinMode|digitalWrite|analogWrite|digitalRead|analogRead|attach|ledcAttachPin)\s*\(\s*(A?\d{1,2})\s*[,)]")


def analyze_code_usage(root: Path) -> CodeUsage:
    usage = CodeUsage()
    root = root.resolve()
    for path in iter_files(root, extensions=FIRMWARE_EXT):
        text = read_text(path)
        if text is None:
            continue
        usage.files_scanned += 1
        rel = path.relative_to(root).as_posix()
        if path.name == "platformio.ini":
            for i, line in enumerate(text.splitlines(), start=1):
                if re.match(r"\s*(board|platform)\s*=", line):
                    usage.board_config.append({"text": line.strip(), "file": rel, "line": i})
                if re.match(r"\s*lib_deps\s*=", line) or re.match(r"\s+[\w/@.-]+\s*$", line):
                    lib = line.split("=", 1)[-1].strip()
                    if lib:
                        usage.includes.append({"lib": lib, "file": rel, "line": i})
            continue
        for i, line in enumerate(text.splitlines(), start=1):
            m = INCLUDE_RE.match(line)
            if m:
                usage.includes.append({"lib": m.group(1), "file": rel, "line": i})
            if path.suffix == ".py":
                pm = PY_IMPORT_RE.match(line)
                if pm:
                    usage.includes.append({"lib": pm.group(1) or pm.group(2), "file": rel, "line": i})
            dm = PIN_DEFINE_RE.match(line)
            if dm:
                name = dm.group("n1") or dm.group("n2") or dm.group("n3")
                value = dm.group("v1") or dm.group("v2") or dm.group("v3")
                if name and value and re.search(r"pin|pwm|led|motor|servo|trig|echo|relay|sensor|en[ab]?\b|in\d|button|buzz", name, re.I):
                    usage.pins.append(PinAssignment(name=name, value=normalize_pin(value) or value, file=rel, line=i, text=line.strip()[:200]))
            for cm in PIN_CALL_RE.finditer(line):
                usage.pins.append(PinAssignment(name=f"{cm.group(1)}()", value=normalize_pin(cm.group(2)) or cm.group(2),
                                                file=rel, line=i, text=line.strip()[:200]))
    return usage


# --------------------------------------------------------------------------- comparison


@dataclass
class BOMComparison:
    records: List[Dict[str, Any]] = field(default_factory=list)  # one per BOM item + code-only parts
    findings: List[Dict[str, Any]] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)


def _match_catalog(text: str) -> Optional[CatalogPart]:
    for part in CATALOG:
        if any(re.search(a, text, re.I) for a in part.aliases):
            return part
    return None


def _regex_to_term(sig: str) -> str:
    """Turns a signature regex such as r"\\bServo\\.h\\b" into a plain search term ("Servo.h")."""
    term = sig.split("|")[0]
    term = re.sub(r"\[[^\]]*\]", "", term)  # drop character classes
    term = re.sub(r"\\[bBsSdDwW][*+?]?", "", term)  # drop \b, \s*, ...
    term = re.sub(r"[\^$()*+?{}]", "", term)
    return term.replace("\\", "").strip()


def _code_signature_hits(root: Path, part: CatalogPart, usage: CodeUsage) -> List[Dict[str, Any]]:
    hits: List[Dict[str, Any]] = []
    if part.kind == "board":
        for cfg in usage.board_config:
            if any(re.search(sig, cfg["text"], re.I) for sig in part.signatures):
                hits.append(cfg)
        return hits
    for inc in usage.includes:
        if any(re.search(sig, inc["lib"], re.I) for sig in part.signatures):
            hits.append({"file": inc["file"], "line": inc["line"], "text": f"uses library {inc['lib']}"})
    if hits:
        return hits
    # Fall back to a code search for the signatures (class names, function calls, identifiers)
    plain_terms = [_regex_to_term(sig) for sig in part.signatures]
    for res in search_code(root, [t for t in plain_terms if len(t) >= 2][:6], 2):
        for h in res.hits:
            if any(re.search(sig, h.text, re.I) for sig in part.signatures):
                hits.append({"file": h.file, "line": h.line, "text": h.text})
    return hits[:5]


def _related_pins(part: Optional[CatalogPart], item: BOMItem, usage: CodeUsage) -> List[PinAssignment]:
    keywords = list(part.pin_keywords) if part else []
    keywords += [w.lower() for w in re.findall(r"[A-Za-z]{4,}", item.name)][:3]
    related = []
    for pa in usage.pins:
        hay = f"{pa.name} {pa.text}".lower()
        if any(k and k in hay for k in keywords):
            related.append(pa)
    return related


def compare_bom_with_code(
    root: Path,
    items: List[BOMItem],
    usage: CodeUsage,
    llm: Optional[LLMClient] = None,
    readme_pins: Optional[List[Tuple[str, str]]] = None,
) -> BOMComparison:
    out = BOMComparison()
    matched_catalog_keys = set()

    for item in items:
        text = f"{item.name} {item.part_number or ''} {item.raw}"
        label = f"{item.part_number} ({item.name})" if item.part_number and item.part_number.lower() not in item.name.lower() else item.name
        part = _match_catalog(text)
        record: Dict[str, Any] = {
            "component_name": item.name,
            "part_number": item.part_number,
            "quantity": item.quantity,
            "designator": item.designator,
            "detected_in_code": False,
            "code_references": [],
            "discrepancy_type": "NONE",
            "details": None,
        }

        if part is None and PASSIVE_RE.search(text):
            record["details"] = "Passive or mechanical part; not expected to appear in code."
            out.records.append(record)
            continue

        if part is not None and part.kind == "board" and not usage.board_config:
            # Without platformio.ini the board is chosen at compile time (arduino-cli --fqbn), so it can't be checked
            matched_catalog_keys.add(part.key)
            record["details"] = "Development board; no platformio.ini, so the target board can't be checked from the code."
            out.records.append(record)
            continue

        if part is not None:
            matched_catalog_keys.add(part.key)
            hits = _code_signature_hits(root, part, usage)
        else:
            # Unknown part: search for its part number / distinctive words, ask the LLM for likely library names
            terms = [t for t in [item.part_number] if t] + [w for w in re.findall(r"[A-Za-z0-9-]{4,}", item.name)
                                                            if w.lower() not in {"module", "sensor", "board", "with", "digital", "analog"}][:3]
            hits = []
            for res in search_code(root, terms, 3):
                hits += [{"file": h.file, "line": h.line, "text": h.text} for h in res.hits]
            if not hits and llm and llm.available:
                data = llm.generate_json(
                    "You know embedded/maker hardware libraries. Respond with JSON only.",
                    f'Part from a bill of materials: "{text.strip()}". List up to 5 library names, header files or '
                    f'class names that firmware using this part would typically contain. JSON: {{"signatures": [str]}}',
                )
                sigs = [s for s in (data or {}).get("signatures", []) if isinstance(s, str)][:5] if isinstance(data, dict) else []
                for res in search_code(root, sigs, 3):
                    hits += [{"file": h.file, "line": h.line, "text": h.text} for h in res.hits]

        record["code_references"] = hits[:5]
        record["detected_in_code"] = bool(hits)

        if not hits:
            record["discrepancy_type"] = "MISSING_IN_CODE"
            certain = part is not None
            where = "the board configuration (platformio.ini)" if part and part.kind == "board" else "the code"
            record["details"] = f"Listed in the BOM ({item.source}) but no usage was found in {where}."
            out.findings.append({
                "title": f"BOM part not used in code: {label}"[:256],
                "description": (
                    f"The bill of materials lists **{label}**"
                    + f", but PartsPilot found no driver library, header, class or configuration for it in {where}. "
                    "Either the part is unused and should be removed from the BOM, or the code that drives it is missing."
                ),
                "category": "BOM_HARDWARE",
                "classification": "VERIFIED" if certain else "SUGGESTED",
                "severity": "HIGH" if certain and part.kind != "board" else "MEDIUM",
                "file_path": item.source,
                "evidence": (
                    f"Searched {usage.files_scanned} source files for "
                    + (", ".join(part.signatures[:4]) if part else "the part number and name")
                    + ": 0 matches."
                ),
            })

        # Pin check: documented pin vs pins configured in code for this part
        documented = [(item.pin, f"{item.source}: {item.raw or item.name}")] if item.pin else []
        if readme_pins:
            name_words = [w.lower() for w in re.findall(r"[A-Za-z]{4,}", item.name)] + (part.pin_keywords if part else [])
            for line, pin in readme_pins:
                if any(w in line.lower() for w in name_words if w):
                    documented.append((pin, f"README: {line}"))
        for doc_pin, doc_src in documented[:2]:
            related = _related_pins(part, item, usage)
            if related and doc_pin not in {p.value for p in related}:
                first = related[0]
                record["discrepancy_type"] = "PIN_MISMATCH"
                record["details"] = f"Documented pin {doc_pin}, code uses {', '.join(sorted({p.value for p in related}))}."
                out.findings.append({
                    "title": f"Pin mismatch for {label}: documented {doc_pin}, code uses {first.value}"[:256],
                    "description": (
                        f"The documentation says **{label}** is connected to pin **{doc_pin}**, but the firmware "
                        f"configures pin **{first.value}** (`{first.name}` in `{first.file}`). Anyone wiring the "
                        "project from the documentation will get a circuit that does not work."
                    ),
                    "category": "BOM_HARDWARE",
                    "classification": "VERIFIED",
                    "severity": "HIGH",
                    "file_path": first.file,
                    "line_number": first.line,
                    "code_snippet": first.text,
                    "evidence": f"Documented: {doc_src}\nCode: {first.file}:{first.line} `{first.text}`",
                })
                break
        out.records.append(record)

    # Code -> BOM: parts the code uses that the BOM doesn't list
    for part in CATALOG:
        if part.key in matched_catalog_keys or part.kind == "board":
            continue
        lib_hits = []
        for inc in usage.includes:
            lib = inc["lib"]
            if lib.lower() in GENERIC_LIBS:
                continue
            # Only strong signatures (libraries / class names) count for code->BOM, not generic words like "motor"
            strong = [s for s in part.signatures if re.search(r"[A-Z]|\\.h|\d", s)]
            if any(re.search(sig, lib, re.I) for sig in strong):
                lib_hits.append(inc)
        if lib_hits:
            first = lib_hits[0]
            out.records.append({
                "component_name": part.label,
                "part_number": None,
                "quantity": None,
                "designator": None,
                "detected_in_code": True,
                "code_references": [{"file": h["file"], "line": h["line"], "text": f"uses library {h['lib']}"} for h in lib_hits[:5]],
                "discrepancy_type": "MISSING_IN_BOM",
                "details": "Used by the code but not listed in the BOM.",
            })
            out.findings.append({
                "title": f"Code uses a part missing from the BOM: {part.label}"[:256],
                "description": (
                    f"The firmware includes `{first['lib']}` (in `{first['file']}`), which drives a **{part.label}**, "
                    "but the bill of materials does not list this part. Someone building the project from the BOM "
                    "would be missing hardware."
                ),
                "category": "BOM_HARDWARE",
                "classification": "VERIFIED",
                "severity": "MEDIUM",
                "file_path": first["file"],
                "line_number": first["line"],
                "code_snippet": f"#include <{first['lib']}>" if first["lib"].endswith(".h") else first["lib"],
                "evidence": f"{first['file']}:{first['line']} includes {first['lib']}; no BOM entry matches {part.label}.",
            })
    return out


def bom_items_to_dicts(items: List[BOMItem]) -> List[Dict[str, Any]]:
    return [asdict(i) for i in items]
