"""Regression tests: build config kept in a subfolder, and passive parts in the BOM."""
from pathlib import Path

from app.agents.tools import bom
from app.sandbox.detector import BuildStrategyDetector, find_project_dir
from app.schemas.sandbox import ProjectType


def test_platformio_in_subfolder_is_detected(tmp_path: Path):
    code = tmp_path / "CODE"
    (code / "src").mkdir(parents=True)
    (code / "platformio.ini").write_text("[env:pico]\nboard = pico\nframework = arduino\n")
    (code / "src" / "main.cpp").write_text("#include <Arduino.h>\nvoid setup(){}\nvoid loop(){}\n")
    (tmp_path / "README.md").write_text("# Space mouse\n")

    d = BuildStrategyDetector.detect(tmp_path)
    assert d.project_type == ProjectType.PLATFORMIO
    assert d.details["project_dir"] == "CODE"
    assert d.manifest_files == ["CODE/platformio.ini"]


def test_root_manifest_wins_over_subfolder(tmp_path: Path):
    (tmp_path / "requirements.txt").write_text("requests\n")
    (tmp_path / "firmware").mkdir()
    (tmp_path / "firmware" / "platformio.ini").write_text("[env:uno]\n")
    assert find_project_dir(tmp_path) is None
    assert BuildStrategyDetector.detect(tmp_path).project_type == ProjectType.PYTHON


def test_manifests_in_library_folders_are_ignored(tmp_path: Path):
    (tmp_path / "lib" / "somelib").mkdir(parents=True)
    (tmp_path / "lib" / "somelib" / "package.json").write_text("{}")
    (tmp_path / "main.c").write_text("int main(){return 0;}\n")
    assert find_project_dir(tmp_path) is None


def test_magnet_is_passive_but_magnetometer_is_not():
    assert bom.PASSIVE_RE.search("10x10x10 mm Neodymium Block Magnet")
    assert bom.PASSIVE_RE.search("3D Printed Knob")
    assert not bom.PASSIVE_RE.search("SmartElex MLX90393 Triple-Axis Magnetometer")


# --- Arduino boards other than the Uno (e.g. bikash-sys/Air-Mouse: ESP32-C3, sketch in Code/air_mouse.ino) ---
from app.agents.strategy import Attempt, build_attempts, detect_arduino_board, diagnose  # noqa: E402
from app.schemas.sandbox import ExecutionResult  # noqa: E402


def _esp32_repo(tmp_path: Path) -> Path:
    (tmp_path / "Code").mkdir()
    (tmp_path / "Code" / "air_mouse.ino").write_text(
        "#include <Wire.h>\n#include <BleMouse.h>\n#include <MPU6050.h>\nBleMouse bleMouse;\nvoid setup(){}\nvoid loop(){}\n")
    (tmp_path / "README.md").write_text("# ESP32-C3 Wireless Air Mouse\nUses an ESP32-C3 Super Mini and MPU6050.\n")
    return tmp_path


def test_esp32c3_sketch_compiles_for_the_right_board_with_libraries(tmp_path: Path):
    root = _esp32_repo(tmp_path)
    assert detect_arduino_board(root, root / "Code" / "air_mouse.ino")[1] == "esp32:esp32:esp32c3"
    a = build_attempts("arduino", root, {"recommended_image": "img"})[0]
    assert "--fqbn esp32:esp32:esp32c3" in a.command
    # sketch folder "Code" doesn't match air_mouse.ino, so a correctly named copy is compiled
    assert "/workspace/.pp_sketch/air_mouse" in a.command
    assert "core install esp32:esp32" in a.setup_command
    assert 'lib install "MPU6050"' in a.setup_command
    assert "--git-url https://github.com/T-vK/ESP32-BLE-Mouse.git" in a.setup_command
    assert a.setup_timeout and a.setup_timeout >= 600


def test_uno_sketch_keeps_the_install_and_retry_behaviour():
    root = Path(__file__).resolve().parents[2] / "sample_projects" / "arduino_sketch_no_bom"
    a = build_attempts("arduino", root, {"recommended_image": "img"})[0]
    assert "--fqbn arduino:avr:uno" in a.command
    assert "lib install" not in (a.setup_command or "")


def _res(**kw):
    base = dict(stage="BUILD", command="x", exit_code=1)
    base.update(kw)
    return ExecutionResult(**base)


def test_firmware_toolchain_problems_are_not_blamed_on_the_project(tmp_path: Path):
    att = Attempt("arduino-compile", "Compile", "img", "arduino-cli compile x", setup_command="arduino-cli core install esp32:esp32",
                  timeout=600)
    setup_fail = diagnose(_res(setup_exit_code=1, stdout="Error downloading tool"), att, 1, tmp_path, "BUILD", "arduino")
    assert setup_fail.outcome == "env_failure"
    timed_out = diagnose(_res(timed_out=True, exit_code=-1), att, 1, tmp_path, "BUILD", "arduino")
    assert timed_out.outcome == "env_failure"


def test_esp32_classic_ble_missing_retries_with_older_core(tmp_path: Path):
    a = build_attempts("arduino", _esp32_repo(tmp_path), {"recommended_image": "img"})[0]
    out = "BleConnectionStatus.h:6:10: fatal error: BLEServer.h: No such file or directory"
    d = diagnose(_res(stdout=out), a, 1, tmp_path, "BUILD", "arduino")
    assert d.outcome == "retry"
    assert "core install esp32:esp32@2.0.17" in d.next_attempt.setup_command
    again = diagnose(_res(stdout=out), d.next_attempt, 2, tmp_path, "BUILD", "arduino")
    assert again.outcome != "retry" or "2.0.17" not in again.reason


def test_plain_word_claims_match_identifiers_and_physical_claims_are_not_reported(tmp_path: Path):
    from app.agents.tools import claims as C
    root = _esp32_repo(tmp_path)
    (root / "Code" / "air_mouse.ino").write_text(
        "#include <BleMouse.h>\nBleMouse bleMouse;\nvoid calibrateGyro(){}\nint scrollDelay=1;\n"
        "void loop(){ bleMouse.click(MOUSE_LEFT); bleMouse.click(MOUSE_RIGHT); }\n")
    def check(text):
        return C.verify_feature_claim(C.Claim(id="C1", text=text, kind="feature", terms=C.extract_terms(text)), root, None)
    assert check("Left and right mouse buttons").status != "unsupported"
    assert check("Gyroscope calibration on startup").status != "unsupported"
    assert check("Hold buttons for scrolling").status != "unsupported"
    assert check("Battery powered").status == "unclear"
    assert check("Compact 3D printable design").status == "unclear"
    missing = check("Exports data with `export_csv`")
    assert missing.status == "unsupported" and missing.classification == "VERIFIED"
