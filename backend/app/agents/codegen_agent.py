from typing import Dict, List, Any, Optional
from app.agents.hardware_state import HardwareWorkflowState


class CodeGenerationAgent:
    """
    Agent 5: Code Generation Agent
    Generates complete, verified Arduino C++ firmware matching the exact pin connections
    derived in the verified wiring plan.
    """

    @classmethod
    def run(cls, state: HardwareWorkflowState) -> Dict[str, Any]:
        trace_entry = {
            "agent": "CodeGenerationAgent",
            "action": "generate_firmware_code",
            "status": "SUCCESS",
        }

        updated_candidates: List[Dict[str, Any]] = []

        for candidate in state.verified_candidates:
            wiring = candidate.get("wiring_plan", [])
            title = candidate.get("title", "")
            target_board = candidate.get("target_board", "Arduino Uno R3")

            code, libs = cls._generate_arduino_code(title, target_board, wiring)

            cand_copy = dict(candidate)
            cand_copy["generated_code"] = code
            cand_copy["required_libraries"] = libs
            cand_copy["build_status"] = "PENDING"
            updated_candidates.append(cand_copy)

        trace_entry["summary"] = f"Generated firmware code for {len(updated_candidates)} candidates."

        return {
            "verified_candidates": updated_candidates,
            "execution_trace": state.execution_trace + [trace_entry],
        }

    @classmethod
    def _generate_arduino_code(
        cls,
        title: str,
        board: str,
        wiring: List[Dict[str, Any]],
    ) -> tuple[str, List[str]]:
        """Generates synthesizable Arduino C++ firmware tailored to the pinout."""
        libs: List[str] = ["Arduino.h"]

        # Parse pins from wiring plan
        trig_pin = "2"
        echo_pin = "4"
        servo_pin = "9"
        led_pin = "13"
        dht_pin = "2"
        pot_pin = "A0"
        has_servo = False
        has_ultrasonic = False
        has_led = False
        has_dht = False
        has_pot = False

        for conn in wiring:
            comp = conn.get("component", "").lower()
            c_pin = conn.get("component_pin", "").upper()
            b_pin = conn.get("board_pin", "").replace("D", "").replace("GPIO", "")

            if "ultrasonic" in comp or "sr04" in comp:
                has_ultrasonic = True
                if "TRIG" in c_pin:
                    trig_pin = b_pin
                elif "ECHO" in c_pin:
                    echo_pin = b_pin

            elif "servo" in comp:
                has_servo = True
                if "SIG" in c_pin or "PWM" in c_pin:
                    servo_pin = b_pin

            elif "led" in comp:
                has_led = True
                if "ANODE" in c_pin or "+" in c_pin or "OUT" in c_pin:
                    led_pin = b_pin

            elif "dht" in comp:
                has_dht = True
                if "DATA" in c_pin or "OUT" in c_pin:
                    dht_pin = b_pin

            elif "pot" in comp or "ldr" in comp:
                has_pot = True
                if "WIPER" in c_pin or "OUT" in c_pin:
                    pot_pin = conn.get("board_pin", "A0")

        # Include libraries
        headers = ["#include <Arduino.h>"]
        if has_servo:
            headers.append("#include <Servo.h>")
            libs.append("Servo")
        if has_dht:
            headers.append("#include <DHT.h>")
            libs.append("DHT sensor library")

        pin_defs = []
        if has_ultrasonic:
            pin_defs.append(f"const int PIN_TRIG = {trig_pin};")
            pin_defs.append(f"const int PIN_ECHO = {echo_pin};")
        if has_servo:
            pin_defs.append(f"const int PIN_SERVO = {servo_pin};")
            pin_defs.append("Servo scannerServo;")
        if has_led:
            pin_defs.append(f"const int PIN_LED = {led_pin};")
        if has_dht:
            pin_defs.append(f"const int PIN_DHT = {dht_pin};")
            pin_defs.append("#define DHTTYPE DHT11")
            pin_defs.append("DHT dht(PIN_DHT, DHTTYPE);")
        if has_pot:
            pin_defs.append(f"const int PIN_ANALOG = {pot_pin};")

        # Setup routine
        setup_lines = [
            "void setup() {",
            "    Serial.begin(115200);",
            f"    Serial.println(F(\"--- PartsPilot Firmware Initialized: {title} ---\"));",
        ]
        if has_ultrasonic:
            setup_lines.append("    pinMode(PIN_TRIG, OUTPUT);")
            setup_lines.append("    pinMode(PIN_ECHO, INPUT);")
            setup_lines.append("    digitalWrite(PIN_TRIG, LOW);")
        if has_led:
            setup_lines.append("    pinMode(PIN_LED, OUTPUT);")
            setup_lines.append("    digitalWrite(PIN_LED, LOW);")
        if has_servo:
            setup_lines.append(f"    scannerServo.attach(PIN_SERVO);")
            setup_lines.append("    scannerServo.write(90); // Center position")
        if has_dht:
            setup_lines.append("    dht.begin();")
        setup_lines.append("    delay(100);")
        setup_lines.append("}")

        # Helper functions
        helpers = []
        if has_ultrasonic:
            helpers.extend([
                "// Measure obstacle distance in centimeters using HC-SR04 pulse timing",
                "long measureDistanceCm() {",
                "    digitalWrite(PIN_TRIG, LOW);",
                "    delayMicroseconds(2);",
                "    digitalWrite(PIN_TRIG, HIGH);",
                "    delayMicroseconds(10);",
                "    digitalWrite(PIN_TRIG, LOW);",
                "    long duration = pulseIn(PIN_ECHO, HIGH, 30000); // 30ms timeout (~5m)",
                "    if (duration == 0) return -1;",
                "    return duration * 0.034 / 2;",
                "}",
            ])

        # Loop routine
        loop_lines = ["void loop() {"]
        if has_ultrasonic and has_servo:
            loop_lines.extend([
                "    // Sweep servo across 180 degrees and take distance readings",
                "    for (int angle = 15; angle <= 165; angle += 15) {",
                "        scannerServo.write(angle);",
                "        delay(60);",
                "        long dist = measureDistanceCm();",
                "        Serial.print(F(\"Angle: \"));",
                "        Serial.print(angle);",
                "        Serial.print(F(\" deg | Distance: \"));",
                "        if (dist > 0) {",
                "            Serial.print(dist);",
                "            Serial.println(F(\" cm\"));",
                "        } else {",
                "            Serial.println(F(\"Out of Range\"));",
                "        }",
                "    }",
                "    for (int angle = 165; angle >= 15; angle -= 15) {",
                "        scannerServo.write(angle);",
                "        delay(60);",
                "    }",
            ])
        elif has_ultrasonic and has_led:
            loop_lines.extend([
                "    long dist = measureDistanceCm();",
                "    Serial.print(F(\"Distance: \"));",
                "    Serial.print(dist);",
                "    Serial.println(F(\" cm\"));",
                "    if (dist > 0 && dist < 20) {",
                "        digitalWrite(PIN_LED, HIGH); // Proximity alert",
                "    } else {",
                "        digitalWrite(PIN_LED, LOW);",
                "    }",
                "    delay(100);",
            ])
        elif has_servo and has_pot:
            loop_lines.extend([
                "    int sensorVal = analogRead(PIN_ANALOG);",
                "    int angle = map(sensorVal, 0, 1023, 0, 180);",
                "    scannerServo.write(angle);",
                "    Serial.print(F(\"Analog: \"));",
                "    Serial.print(sensorVal);",
                "    Serial.print(F(\" -> Angle: \"));",
                "    Serial.println(angle);",
                "    delay(20);",
            ])
        elif has_servo:
            loop_lines.extend([
                "    scannerServo.write(0);",
                "    delay(1000);",
                "    scannerServo.write(90);",
                "    delay(1000);",
                "    scannerServo.write(180);",
                "    delay(1000);",
            ])
        elif has_dht:
            loop_lines.extend([
                "    float h = dht.readHumidity();",
                "    float t = dht.readTemperature();",
                "    if (!isnan(h) && !isnan(t)) {",
                "        Serial.print(F(\"Temp: \"));",
                "        Serial.print(t);",
                "        Serial.print(F(\" C | Humidity: \"));",
                "        Serial.print(h);",
                "        Serial.println(F(\" %\"));",
                "    }",
                "    delay(2000);",
            ])
        elif has_pot and has_led:
            loop_lines.extend([
                "    int val = analogRead(PIN_ANALOG);",
                "    if (val < 400) {",
                "        digitalWrite(PIN_LED, HIGH);",
                "    } else {",
                "        digitalWrite(PIN_LED, LOW);",
                "    }",
                "    delay(100);",
            ])
        else:
            loop_lines.extend([
                "    Serial.println(F(\"PartsPilot System Operational\"));",
                "    delay(1000);",
            ])

        loop_lines.append("}")

        # Assemble full C++ file
        sections = [
            f"/*\n * PartsPilot Auto-Generated Firmware\n * Project: {title}\n * Target: {board}\n * Safety Warning: Connect Common Ground (GND) when using external power.\n */\n",
            "\n".join(headers),
            "",
            "\n".join(pin_defs),
            "",
            "\n".join(helpers) if helpers else "",
            "",
            "\n".join(setup_lines),
            "",
            "\n".join(loop_lines),
            "",
        ]

        full_code = "\n".join(s for s in sections if s)
        return full_code, libs
