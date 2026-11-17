# Sample Projects for Testing and Verification

This directory holds representative project repositories used to validate PartsPilot's agentic evaluation capabilities:

1. `good_python_project/`: A verified Python package with passing tests, aligned README claims, and valid dependencies.
2. `bad_bom_arduino_project/`: An Arduino/PlatformIO IoT project with deliberate hardware/software drift (e.g. BOM specifies Pin 9 for PWM, code drives Pin 5; BOM lists BMP280, code never imports driver).
3. `failing_build_project/`: A project with syntax errors or failing unit tests, demonstrating deterministic failure reporting.
