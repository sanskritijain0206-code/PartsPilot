import os
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple

from app.schemas.sandbox import (
    ProjectType,
    BuildSystem,
    ProjectDetectionResponse,
)


# Folders that never hold the project's own build manifest
_SKIP_DIRS = {"node_modules", ".git", ".pio", ".venv", "venv", "env", "__pycache__", "dist", "build", "vendor",
              "third_party", "lib", "libs", "libraries", "examples", "example", "docs", "test", "tests", ".github"}
_ROOT_MANIFESTS = ("platformio.ini", "package.json", "pyproject.toml", "requirements.txt", "setup.py")
_MAX_DEPTH = 3


def find_project_dir(repo_path: Path) -> Optional[Path]:
    """
    Many student repos keep the code in a subfolder (e.g. CODE/platformio.ini, firmware/, backend/).
    If the repository root has no build manifest, return the shallowest subfolder that has one
    (PlatformIO first, then Node, then Python). Returns None if the root has one or nothing is found.
    """
    if any((repo_path / m).is_file() for m in _ROOT_MANIFESTS):
        return None
    best: Optional[Tuple[int, int, str, Path]] = None
    for dirpath, dirnames, filenames in os.walk(repo_path):
        here = Path(dirpath)
        depth = len(here.relative_to(repo_path).parts)
        dirnames[:] = sorted(d for d in dirnames if not d.startswith(".") and d.lower() not in _SKIP_DIRS)
        if depth >= _MAX_DEPTH:
            dirnames[:] = []
        if depth == 0:
            continue
        for rank, manifest in enumerate(_ROOT_MANIFESTS):
            if manifest in filenames:
                key = (depth, rank, here.as_posix(), here)
                if best is None or key[:3] < best[:3]:
                    best = key
                break
    return best[3] if best else None


class BuildStrategyDetector:
    """
    Analyzes repository filesystem to detect project technology,
    manifest files, test harnesses, and selects the corresponding
    runner image and build/test commands.
    """

    @classmethod
    def detect(cls, repo_path: Path) -> ProjectDetectionResponse:
        repo_path = Path(repo_path)
        if not repo_path.exists() or not repo_path.is_dir():
            return ProjectDetectionResponse(
                project_type=ProjectType.UNKNOWN,
                build_system=BuildSystem.NONE,
                manifest_files=[],
                test_framework=None,
                recommended_image="partspilot-runner-python:latest",
                build_command=None,
                test_command=None,
                details={"error": f"Path '{repo_path}' does not exist or is not a directory."},
            )

        # Code kept in a subfolder (e.g. CODE/platformio.ini): detect there and remember the folder
        sub = find_project_dir(repo_path)
        if sub is not None:
            inner = cls.detect(sub)
            if inner.project_type != ProjectType.UNKNOWN:
                rel = sub.relative_to(repo_path).as_posix()
                return inner.model_copy(update={
                    "manifest_files": [f"{rel}/{m}" for m in inner.manifest_files],
                    "details": {**(inner.details or {}), "project_dir": rel},
                })

        # Scan repository for characteristic files
        manifests: List[str] = []
        has_pyproject = (repo_path / "pyproject.toml").exists()
        has_requirements = (repo_path / "requirements.txt").exists()
        has_setup_py = (repo_path / "setup.py").exists()
        has_package_json = (repo_path / "package.json").exists()
        has_platformio_ini = (repo_path / "platformio.ini").exists()
        
        # Check for Arduino .ino files
        ino_files = list(repo_path.glob("*.ino")) + list(repo_path.glob("**/*.ino"))
        has_arduino_ino = len(ino_files) > 0

        # Check for test files
        has_python_tests = any(repo_path.glob("**/test_*.py")) or any(repo_path.glob("**/*_test.py")) or (repo_path / "tests").is_dir()
        
        # Collect manifest files
        if has_pyproject:
            manifests.append("pyproject.toml")
        if has_requirements:
            manifests.append("requirements.txt")
        if has_setup_py:
            manifests.append("setup.py")
        if has_package_json:
            manifests.append("package.json")
        if has_platformio_ini:
            manifests.append("platformio.ini")
        if has_arduino_ino:
            manifests.extend([f.name for f in ino_files[:5]])

        # 1. Embedded / Firmware Projects (PlatformIO & Arduino)
        if has_platformio_ini:
            return ProjectDetectionResponse(
                project_type=ProjectType.PLATFORMIO,
                build_system=BuildSystem.PLATFORMIO,
                manifest_files=manifests,
                test_framework="unity",
                recommended_image="partspilot-runner-embedded:latest",
                build_command="pio run",
                test_command="pio test",
                details={"framework": "platformio", "config_file": "platformio.ini"},
            )

        if has_arduino_ino and not (has_pyproject or has_package_json):
            sketch_file = ino_files[0].name
            return ProjectDetectionResponse(
                project_type=ProjectType.ARDUINO,
                build_system=BuildSystem.ARDUINO_CLI,
                manifest_files=manifests,
                test_framework=None,
                recommended_image="partspilot-runner-embedded:latest",
                build_command=f"arduino-cli compile --fqbn arduino:avr:uno {sketch_file}",
                test_command=None,
                details={"framework": "arduino", "sketch": sketch_file},
            )

        # 2. Node.js / TypeScript Projects
        if has_package_json:
            # Check if hybrid (both python and node)
            if has_pyproject or has_requirements:
                return ProjectDetectionResponse(
                    project_type=ProjectType.HYBRID,
                    build_system=BuildSystem.NPM,
                    manifest_files=manifests,
                    test_framework="npm test / pytest",
                    recommended_image="partspilot-runner-node:latest",
                    build_command="npm run build --if-present",
                    test_command="npm test",
                    details={"primary": "node", "secondary": "python"},
                )

            return ProjectDetectionResponse(
                project_type=ProjectType.NODE,
                build_system=BuildSystem.NPM,
                manifest_files=manifests,
                test_framework="npm test",
                recommended_image="partspilot-runner-node:latest",
                build_command="npm run build --if-present",
                test_command="npm test",
                details={"framework": "node"},
            )

        # 3. Python Projects
        if has_pyproject or has_requirements or has_setup_py or has_python_tests:
            build_sys = BuildSystem.PYPROJECT if has_pyproject else BuildSystem.REQUIREMENTS
            test_cmd = "pytest -v" if has_python_tests else None

            # Safe offline build syntax check for python
            build_cmd = "python3 -m compileall -q ."

            return ProjectDetectionResponse(
                project_type=ProjectType.PYTHON,
                build_system=build_sys,
                manifest_files=manifests,
                test_framework="pytest" if has_python_tests else None,
                recommended_image="partspilot-runner-python:latest",
                build_command=build_cmd,
                test_command=test_cmd,
                details={"has_tests": has_python_tests},
            )

        # 4. Unknown
        return ProjectDetectionResponse(
            project_type=ProjectType.UNKNOWN,
            build_system=BuildSystem.NONE,
            manifest_files=manifests,
            test_framework=None,
            recommended_image="partspilot-runner-python:latest",
            build_command=None,
            test_command=None,
            details={"warning": "No recognized build manifests found."},
        )
