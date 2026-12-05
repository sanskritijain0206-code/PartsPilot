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
