# Sample Projects

Small repositories with known problems ("seeded faults"), used to test PartsPilot and to demo it without internet access.
In the app, choose **Try a sample** on the New Review page, or submit `sample://<folder-name>` as the repository.

| Sample | What it contains | What PartsPilot should report |
|---|---|---|
| `good_python_project/` | Healthy Python package with passing tests | Pass (no README, so one finding about that) |
| `failing_build_project/` | Python file with a syntax error | Build fails → verdict Fail |
| `failing_test_project/` | Unit test that always fails | Tests fail → verdict Fail |
| `readme_claims_project/` | README claims `export_csv`, `plot_history` and a `requirements.txt` that don't exist | Unsupported README claims, broken setup step |
| `bad_bom_arduino_project/` | PlatformIO rover: BMP280 in BOM but never used, Servo used but not in BOM, PWM pin documented as 9 but code uses 5 | BOM mismatches in both directions + pin mismatch |
