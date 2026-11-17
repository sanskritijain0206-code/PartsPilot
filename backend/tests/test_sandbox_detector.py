from pathlib import Path
from app.sandbox.detector import BuildStrategyDetector
from app.schemas.sandbox import ProjectType, BuildSystem

BASE_DIR = Path(__file__).resolve().parent.parent.parent
SAMPLE_PROJECTS_DIR = BASE_DIR / "sample_projects"


def test_detect_good_python_project():
    path = SAMPLE_PROJECTS_DIR / "good_python_project"
    res = BuildStrategyDetector.detect(path)

    assert res.project_type == ProjectType.PYTHON
    assert res.build_system == BuildSystem.PYPROJECT
    assert "pyproject.toml" in res.manifest_files
    assert res.test_framework == "pytest"
    assert res.recommended_image == "partspilot-runner-python:latest"
    assert res.build_command == "python3 -m compileall -q ."
    assert res.test_command == "pytest -v"


def test_detect_embedded_platformio_project():
    path = SAMPLE_PROJECTS_DIR / "bad_bom_arduino_project"
    res = BuildStrategyDetector.detect(path)

    assert res.project_type == ProjectType.PLATFORMIO
    assert res.build_system == BuildSystem.PLATFORMIO
    assert "platformio.ini" in res.manifest_files
    assert res.recommended_image == "partspilot-runner-embedded:latest"
    assert res.build_command == "pio run"
    assert res.test_command == "pio test"


def test_detect_non_existent_directory():
    res = BuildStrategyDetector.detect(Path("/non/existent/path/for/partspilot/test"))
    assert res.project_type == ProjectType.UNKNOWN
    assert res.build_system == BuildSystem.NONE
    assert "does not exist" in res.details["error"]


def test_detect_arduino_sketch_project(tmp_path):
    sketch_dir = tmp_path / "blink_project"
    sketch_dir.mkdir()
    (sketch_dir / "blink.ino").write_text("void setup() {} void loop() {}")

    res = BuildStrategyDetector.detect(sketch_dir)
    assert res.project_type == ProjectType.ARDUINO
    assert res.build_system == BuildSystem.ARDUINO_CLI
    assert "blink.ino" in res.manifest_files
    assert "arduino-cli compile" in res.build_command
