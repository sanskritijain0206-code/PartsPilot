import json
from typing import Dict, List, Any, Optional
from app.agents.hardware_state import HardwareWorkflowState
from app.services.component_catalog import ComponentCatalogService, BUILTIN_COMPONENT_CATALOG


class ProjectGenerationAgent:
    """
    Agent 3: Project Generation Agent
    Generates 3 to 5 feasible embedded systems projects matching available components,
    plus targeted 'One-Part-Away' candidates.
    """

    @classmethod
    def run(cls, state: HardwareWorkflowState) -> Dict[str, Any]:
        trace_entry = {
            "agent": "ProjectGenerationAgent",
            "action": "generate_candidate_projects",
            "status": "SUCCESS",
        }

        # Determine target board
        target_board = state.target_board_preference
        if not target_board:
            if state.available_microcontrollers:
                target_board = state.available_microcontrollers[0]
            else:
                target_board = "Arduino Uno R3"

        inv_names = [item["name"].lower() for item in state.normalized_inventory]
        inv_categories = state.inventory_categories

        candidates: List[Dict[str, Any]] = []

        # ----------------------------------------------------------------------
        # Pattern 1: Ultrasonic Radar / Distance-Controlled Servo / Alarm
        # ----------------------------------------------------------------------
        has_ultrasonic = any("ultrasonic" in n or "hc-sr04" in n or "sr04" in n for n in inv_names)
        has_servo = any("servo" in n or "sg90" in n for n in inv_names)
        has_buzzer = any("buzzer" in n for n in inv_names)
        has_led = any("led" in n and "oled" not in n for n in inv_names)
        has_oled = any("oled" in n or "ssd1306" in n for n in inv_names)
        has_lcd = any("lcd" in n or "1602" in n for n in inv_names)
        has_dht = any("dht" in n for n in inv_names)
        has_pot = any("potentiometer" in n or "pot" in n for n in inv_names)
        has_ldr = any("ldr" in n or "light sensor" in n or "photoresistor" in n for n in inv_names)
        has_button = any("button" in n or "switch" in n for n in inv_names)

        # Candidate: Ultrasonic Distance Scanner / Radar
        if has_ultrasonic and has_servo:
            candidates.append({
                "title": "Ultrasonic Radar & Object Sweeper",
                "description": "Scans the environment across a 180-degree field of view using a servo-mounted ultrasonic sensor to detect obstacle distances in real time.",
                "working_principle": "The microcontroller steps the SG90 servo motor from 0 to 180 degrees. At each step, a 10-microsecond trigger pulse is emitted on HC-SR04 TRIG. The returned ECHO pulse width measures obstacle distance (Distance = Duration * 0.034 / 2).",
                "target_board": target_board,
                "difficulty": "INTERMEDIATE",
                "estimated_complexity": "MEDIUM",
                "required_components": [
                    {"name": "Arduino Uno R3", "quantity": 1},
                    {"name": "HC-SR04 Ultrasonic Sensor", "quantity": 1},
                    {"name": "SG90 Micro Servo", "quantity": 1},
                    {"name": "External 5V Power Supply", "quantity": 1, "notes": "Mandatory for servo stall current protection"},
                    {"name": "Jumper Wires", "quantity": 10},
                ],
            })

        # Candidate: Ultrasonic Parking Sensor / Proximity Alarm
        if has_ultrasonic and (has_led or has_buzzer):
            req_parts = [
                {"name": "Arduino Uno R3", "quantity": 1},
                {"name": "HC-SR04 Ultrasonic Sensor", "quantity": 1},
            ]
            if has_led:
                req_parts.append({"name": "LED", "quantity": 1})
                req_parts.append({"name": "220 ohm Resistor", "quantity": 1, "notes": "Current-limiting series resistor"})
            if has_buzzer:
                req_parts.append({"name": "Buzzer", "quantity": 1})
            req_parts.append({"name": "Jumper Wires", "quantity": 8})

            candidates.append({
                "title": "Smart Ultrasonic Proximity & Parking Alarm",
                "description": "Measures obstacle proximity and triggers progressive audio-visual alerts (frequency of beeps/flashes increases as obstacle gets closer).",
                "working_principle": "Calculates distance continuously via HC-SR04 echo timing. An inverse proportional delay drives LED strobe and buzzer tone frequency to signal imminent collision.",
                "target_board": target_board,
                "difficulty": "BEGINNER",
                "estimated_complexity": "LOW",
                "required_components": req_parts,
            })

        # Candidate: Servo Sweep Controller
        if has_servo:
            req_parts = [
                {"name": "Arduino Uno R3", "quantity": 1},
                {"name": "SG90 Micro Servo", "quantity": 1},
                {"name": "External 5V Power Supply", "quantity": 1, "notes": "Required for servo power"},
                {"name": "Jumper Wires", "quantity": 6},
            ]
            if has_pot:
                req_parts.append({"name": "Potentiometer 10k", "quantity": 1})
                title = "Analog Dial Servo Position Controller"
                desc = "Directly positions the servo angle (0 to 180 degrees) proportional to an analog potentiometer input."
                principle = "Arduino reads potentiometer analog voltage (0-1023 on ADC pin A0) and maps the reading linearly to 0-180 degrees with `map(val, 0, 1023, 0, 180)` to control the servo PWM signal."
            else:
                title = "Automated Precision Servo Sweep & Actuator",
                desc = "Automates back-and-forth angular sweeping with programmable step speed and angle hold intervals."
                principle = "Generates calibrated 50Hz PWM signal using Timer1 PWM. Pulse width ranges from 1000us (0 deg) to 2000us (180 deg)."

            candidates.append({
                "title": title if isinstance(title, str) else title[0],
                "description": desc,
                "working_principle": principle,
                "target_board": target_board,
                "difficulty": "BEGINNER",
                "estimated_complexity": "LOW",
                "required_components": req_parts,
            })

        # Candidate: Temperature & Humidity Monitor (DHT11 / DHT22)
        if has_dht:
            req_parts = [
                {"name": "Arduino Uno R3", "quantity": 1},
                {"name": "DHT11 Temperature and Humidity Sensor", "quantity": 1},
                {"name": "Jumper Wires", "quantity": 6},
            ]
            if has_oled:
                req_parts.append({"name": "SSD1306 0.96 inch I2C OLED Display", "quantity": 1})
            elif has_lcd:
                req_parts.append({"name": "LCD 1602 Display with I2C", "quantity": 1})

            candidates.append({
                "title": "Smart Climate & Environment Telemetry Monitor",
                "description": "Reads ambient temperature and relative humidity and displays live readings on an I2C display or Serial monitor.",
                "working_principle": "Polls the capacitive humidity sensor and NTC thermistor inside the DHT11 using a single-wire digital handshake protocol every 2 seconds.",
                "target_board": target_board,
                "difficulty": "BEGINNER",
                "estimated_complexity": "LOW",
                "required_components": req_parts,
            })

        # Candidate: Automated Light-Activated Night Lamp (LDR + LED)
        if has_ldr or (has_led and has_pot):
            req_parts = [
                {"name": "Arduino Uno R3", "quantity": 1},
                {"name": "LED", "quantity": 1},
                {"name": "220 ohm Resistor", "quantity": 1, "notes": "Series current-limiting resistor"},
                {"name": "Jumper Wires", "quantity": 6},
            ]
            if has_ldr:
                req_parts.append({"name": "Photoresistor LDR", "quantity": 1})
            else:
                req_parts.append({"name": "Potentiometer 10k", "quantity": 1})

            candidates.append({
                "title": "Automatic Daylight-Responsive Night Light",
                "description": "Automatically illuminates an LED indicator when ambient light drops below a calibrated threshold.",
                "working_principle": "A photoresistor or potentiometer in a voltage divider creates an analog voltage proportional to ambient illumination. When analogRead(A0) falls below threshold, the digital output D13 triggers HIGH.",
                "target_board": target_board,
                "difficulty": "BEGINNER",
                "estimated_complexity": "LOW",
                "required_components": req_parts,
            })

        # ----------------------------------------------------------------------
        # ONE-PART-AWAY CANDIDATES
        # ----------------------------------------------------------------------
        if state.include_one_part_away:
            # If user has Uno + HC-SR04 but NO Servo
            if has_ultrasonic and not has_servo:
                candidates.append({
                    "title": "Interactive Ultrasonic Radar System",
                    "description": "Sweep a 180-degree field of view to map obstacle boundaries and detect incoming motion.",
                    "working_principle": "Requires a servo motor to mechanically rotate the ultrasonic sensor head across angular azimuths.",
                    "target_board": target_board,
                    "difficulty": "INTERMEDIATE",
                    "estimated_complexity": "MEDIUM",
                    "required_components": [
                        {"name": "Arduino Uno R3", "quantity": 1},
                        {"name": "HC-SR04 Ultrasonic Sensor", "quantity": 1},
                        {"name": "SG90 Micro Servo", "quantity": 1, "notes": "Missing part: Actuator needed to rotate sensor"},
                        {"name": "External 5V Power Supply", "quantity": 1},
                        {"name": "Jumper Wires", "quantity": 8},
                    ],
                })

            # If user has Uno + Servo but NO Ultrasonic sensor
            if has_servo and not has_ultrasonic:
                candidates.append({
                    "title": "Autonomous Obstacle-Avoiding Servo Turret",
                    "description": "Automatically turns the servo away from obstacles detected within 20cm.",
                    "working_principle": "Ultrasonic sensor detects obstacle and commands servo to pivot away from the barrier.",
                    "target_board": target_board,
                    "difficulty": "INTERMEDIATE",
                    "estimated_complexity": "MEDIUM",
                    "required_components": [
                        {"name": "Arduino Uno R3", "quantity": 1},
                        {"name": "SG90 Micro Servo", "quantity": 1},
                        {"name": "HC-SR04 Ultrasonic Sensor", "quantity": 1, "notes": "Missing part: Needed for obstacle distance detection"},
                        {"name": "External 5V Power Supply", "quantity": 1},
                        {"name": "Jumper Wires", "quantity": 8},
                    ],
                })

            # If user has Uno + Sensors but NO Display
            if not has_oled and not has_lcd:
                candidates.append({
                    "title": "Compact OLED Heads-Up Telemetry Dashboard",
                    "description": "Displays live sensor telemetry, diagnostics, and system status on a crisp 0.96-inch 128x64 graphical OLED.",
                    "working_principle": "Uses I2C bus (SDA/SCL) to transmit formatted graphical frames to the SSD1306 controller without requiring bulky parallel wiring.",
                    "target_board": target_board,
                    "difficulty": "INTERMEDIATE",
                    "estimated_complexity": "MEDIUM",
                    "required_components": [
                        {"name": target_board, "quantity": 1},
                        {"name": "SSD1306 0.96 inch I2C OLED Display", "quantity": 1, "notes": "Missing part: Visual display for real-time telemetry"},
                        {"name": "Jumper Wires", "quantity": 6},
                    ],
                })

        # Cap candidates according to max_candidates
        selected_candidates = candidates[:state.max_candidates]
        trace_entry["summary"] = f"Generated {len(selected_candidates)} candidate projects for {target_board}."

        return {
            "project_candidates": selected_candidates,
            "execution_trace": state.execution_trace + [trace_entry],
        }
