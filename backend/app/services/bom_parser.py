import csv
import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

logger = logging.getLogger("partspilot.bom_parser")


class ParsedBOMItem(BaseModel):
    name: str = Field(..., description="Component or part name")
    part_number: Optional[str] = None
    designator: Optional[str] = None  # e.g., U1, R1, D9, GPIO5
    quantity: int = 1
    description: Optional[str] = None
    category: str = "other"  # sensor, motor_driver, microcontroller, actuator, display, passive, ic, other
    raw_source: str = ""  # filename where it was found


class BOMParser:
    """
    Parses hardware Bill of Materials (BOM) files in CSV, JSON, and Markdown table formats.
    """

    _CATEGORY_RULES = [
        (re.compile(r"\b(bmp\d+|bme\d+|dht\d+|mpu\d+|hcsr\d+|ultrasonic|therm|temp|humidity|gyro|accel|pressure|light|ldr|pir|sensor)\b", re.I), "sensor"),
        (re.compile(r"\b(l298n?|l293d?|drv\d+|tb6612|a4988|motor\s*driver|stepper|servo|esc)\b", re.I), "motor_driver"),
        (re.compile(r"\b(arduino|esp32|esp8266|stm32|rp2040|raspberry\s*pi|atmega\d*|attiny\d*|mcu|microcontroller)\b", re.I), "microcontroller"),
        (re.compile(r"\b(motor|relay|solenoid|buzzer|speaker|actuator)\b", re.I), "actuator"),
        (re.compile(r"\b(oled|lcd|display|screen|ssd1306|ili9341|e-paper|epd)\b", re.I), "display"),
        (re.compile(r"\b(resistor|capacitor|inductor|diode|led|switch|button|potentiometer|fuse)\b", re.I), "passive"),
        (re.compile(r"\b(ic|chip|opamp|comparator|regulator|converter|max\d+|lm\d+)\b", re.I), "ic"),
    ]

    @classmethod
    def classify_category(cls, name: str, description: Optional[str] = None) -> str:
        text = f"{name} {description or ''}".lower()
        for pattern, cat in cls._CATEGORY_RULES:
            if pattern.search(text):
                return cat
        return "other"

    @classmethod
    def parse_csv(cls, file_content: str, source_name: str = "BOM.csv") -> List[ParsedBOMItem]:
        items: List[ParsedBOMItem] = []
        try:
            lines = [line.strip() for line in file_content.splitlines() if line.strip()]
            if not lines:
                return []
            reader = csv.DictReader(lines)
            if not reader.fieldnames:
                return []

            # Map field names case-insensitively
            field_map: Dict[str, str] = {}
            for f in reader.fieldnames:
                if not f:
                    continue
                low = f.strip().lower().replace(" ", "_").replace("-", "_")
                field_map[low] = f

            name_col = (
                field_map.get("component")
                or field_map.get("component_name")
                or field_map.get("part")
                or field_map.get("part_name")
                or field_map.get("item")
                or field_map.get("name")
                or field_map.get("description")
            )
            pn_col = field_map.get("part_number") or field_map.get("part_no") or field_map.get("mpn") or field_map.get("model")
            des_col = field_map.get("designator") or field_map.get("reference") or field_map.get("ref") or field_map.get("pin")
            qty_col = field_map.get("quantity") or field_map.get("qty") or field_map.get("count")
            desc_col = field_map.get("description") or field_map.get("details") or field_map.get("notes")

            for row in reader:
                name_val = row.get(name_col, "").strip() if name_col else ""
                if not name_val:
                    continue
                # If name is just a number (e.g. Item 1), fall back to part number or description
                if name_val.isdigit() and desc_col and row.get(desc_col):
                    name_val = row.get(desc_col, "").strip()

                pn_val = row.get(pn_col, "").strip() if pn_col else None
                des_val = row.get(des_col, "").strip() if des_col else None
                desc_val = row.get(desc_col, "").strip() if desc_col else None

                qty = 1
                if qty_col and row.get(qty_col):
                    try:
                        qty = int(re.sub(r"[^\d]", "", row.get(qty_col, "1")) or "1")
                    except ValueError:
                        qty = 1

                category = cls.classify_category(name_val, desc_val)
                items.append(
                    ParsedBOMItem(
                        name=name_val,
                        part_number=pn_val or name_val,
                        designator=des_val,
                        quantity=max(qty, 1),
                        description=desc_val,
                        category=category,
                        raw_source=source_name,
                    )
                )
        except Exception as exc:
            logger.warning("Error parsing CSV BOM from %s: %s", source_name, exc)
        return items

    @classmethod
    def parse_json(cls, file_content: str, source_name: str = "bom.json") -> List[ParsedBOMItem]:
        items: List[ParsedBOMItem] = []
        try:
            data = json.loads(file_content)
            raw_list: List[Dict[str, Any]] = []
            if isinstance(data, list):
                raw_list = data
            elif isinstance(data, dict):
                # Check common nested keys: "components", "parts", "bom", "items"
                for key in ["components", "parts", "bom", "items", "hardware"]:
                    if key in data and isinstance(data[key], list):
                        raw_list = data[key]
                        break
                if not raw_list:
                    # Single component dict or key-value map
                    raw_list = [data]

            for entry in raw_list:
                if not isinstance(entry, dict):
                    continue
                name = (
                    entry.get("name")
                    or entry.get("component")
                    or entry.get("part")
                    or entry.get("part_name")
                    or entry.get("item")
                )
                if not name:
                    continue
                pn = entry.get("part_number") or entry.get("part_no") or entry.get("model") or entry.get("mpn")
                des = entry.get("designator") or entry.get("reference") or entry.get("pin")
                desc = entry.get("description") or entry.get("details")
                qty = entry.get("quantity", entry.get("qty", 1))
                try:
                    qty = int(qty)
                except (ValueError, TypeError):
                    qty = 1

                items.append(
                    ParsedBOMItem(
                        name=str(name).strip(),
                        part_number=str(pn).strip() if pn else str(name).strip(),
                        designator=str(des).strip() if des else None,
                        quantity=max(qty, 1),
                        description=str(desc).strip() if desc else None,
                        category=cls.classify_category(str(name), str(desc) if desc else None),
                        raw_source=source_name,
                    )
                )
        except Exception as exc:
            logger.warning("Error parsing JSON BOM from %s: %s", source_name, exc)
        return items

    @classmethod
    def parse_markdown_tables(cls, markdown_text: str, source_name: str = "README.md") -> List[ParsedBOMItem]:
        """
        Extracts BOM items from Markdown tables matching hardware / component headers.
        """
        items: List[ParsedBOMItem] = []
        lines = markdown_text.splitlines()
        table_lines: List[str] = []
        in_table = False

        for line in lines:
            stripped = line.strip()
            if stripped.startswith("|") and stripped.endswith("|"):
                in_table = True
                table_lines.append(stripped)
            else:
                if in_table and len(table_lines) >= 3:
                    items.extend(cls._parse_single_md_table(table_lines, source_name))
                in_table = False
                table_lines = []

        if in_table and len(table_lines) >= 3:
            items.extend(cls._parse_single_md_table(table_lines, source_name))

        return items

    @classmethod
    def _parse_single_md_table(cls, table_lines: List[str], source_name: str) -> List[ParsedBOMItem]:
        items: List[ParsedBOMItem] = []
        if len(table_lines) < 3:
            return []

        # Parse header
        raw_headers = [c.strip() for c in table_lines[0].strip("|").split("|")]
        header_lower = [h.lower() for h in raw_headers]

        # Check if table looks like a BOM / hardware list
        bom_indicators = {"component", "part", "hardware", "sensor", "module", "device", "item", "qty", "quantity"}
        if not any(any(ind in h for ind in bom_indicators) for h in header_lower):
            return []

        # Find columns
        name_idx = next((i for i, h in enumerate(header_lower) if any(k in h for k in ["component", "part", "item", "hardware", "sensor", "module"])), None)
        pn_idx = next((i for i, h in enumerate(header_lower) if any(k in h for k in ["part number", "part no", "model", "mpn"])), None)
        qty_idx = next((i for i, h in enumerate(header_lower) if any(k in h for k in ["qty", "quantity", "count"])), None)
        des_idx = next((i for i, h in enumerate(header_lower) if any(k in h for k in ["designator", "pin", "ref", "gpio"])), None)
        desc_idx = next((i for i, h in enumerate(header_lower) if any(k in h for k in ["description", "detail", "note", "function"])), None)

        if name_idx is None:
            return []

        for row_line in table_lines[2:]:  # Skip header and separator
            cells = [c.strip() for c in row_line.strip("|").split("|")]
            if len(cells) <= name_idx:
                continue
            name_val = cells[name_idx]
            if not name_val or name_val.startswith("---"):
                continue

            pn_val = cells[pn_idx] if pn_idx is not None and len(cells) > pn_idx else None
            des_val = cells[des_idx] if des_idx is not None and len(cells) > des_idx else None
            desc_val = cells[desc_idx] if desc_idx is not None and len(cells) > desc_idx else None

            qty = 1
            if qty_idx is not None and len(cells) > qty_idx:
                try:
                    qty = int(re.sub(r"[^\d]", "", cells[qty_idx]) or "1")
                except ValueError:
                    qty = 1

            category = cls.classify_category(name_val, desc_val)
            items.append(
                ParsedBOMItem(
                    name=name_val,
                    part_number=pn_val or name_val,
                    designator=des_val,
                    quantity=max(qty, 1),
                    description=desc_val,
                    category=category,
                    raw_source=source_name,
                )
            )
        return items

    @classmethod
    def parse_file(cls, file_path: Path, relative_name: str) -> List[ParsedBOMItem]:
        if not file_path.exists() or not file_path.is_file():
            return []
        try:
            content = file_path.read_text(encoding="utf-8", errors="replace")
            suffix = file_path.suffix.lower()
            if suffix == ".csv" or suffix == ".tsv":
                return cls.parse_csv(content, source_name=relative_name)
            elif suffix == ".json":
                return cls.parse_json(content, source_name=relative_name)
            elif suffix in (".md", ".txt"):
                return cls.parse_markdown_tables(content, source_name=relative_name)
        except Exception as exc:
            logger.warning("Could not read BOM file %s: %s", file_path, exc)
        return []
