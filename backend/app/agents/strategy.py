"""
Build and test strategies, and failure diagnosis.

For each project type the agent has an ordered list of attempts. After every attempt it
diagnoses the result: success, a project fault (report it), an environment problem it can work
around (retry another way), or an environment problem it can't fix (flag it, don't blame the project).
"""

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from app.config import settings
from app.schemas.sandbox import ExecutionResult

PY_DEPS_DIR = "/workspace/.pp_deps"
PY_ENV = {"PYTHONPATH": f"/workspace:/workspace/src:{PY_DEPS_DIR}", "PIP_DISABLE_PIP_VERSION_CHECK": "1"}
NODE_ENV = {"npm_config_cache": "/workspace/.npm-cache", "npm_config_update_notifier": "false"}
PIO_ENV = {
    "PLATFORMIO_CORE_DIR": "/workspace/.pio-core",
    "PLATFORMIO_SETTING_ENABLE_TELEMETRY": "No",
    "PLATFORMIO_SETTING_CHECK_PLATFORMIO_INTERVAL": "9999",
}
ARDUINO_ENV = {
    "ARDUINO_DIRECTORIES_DATA": "/workspace/.arduino15",
    "ARDUINO_DIRECTORIES_DOWNLOADS": "/workspace/.arduino15/staging",
    "ARDUINO_DIRECTORIES_USER": "/workspace/.arduino-user",
}


@dataclass
class Attempt:
    name: str
    description: str
    image: str
    command: str
    setup_command: Optional[str] = None
    env: Dict[str, str] = field(default_factory=dict)
    timeout: Optional[int] = None
    needs_deps: bool = False
    setup_timeout: Optional[int] = None


@dataclass
class Diagnosis:
    outcome: str  # success | project_failure | env_failure | retry | no_tests
    reason: str
    next_attempt: Optional[Attempt] = None


def _python_deps_command(root: Path) -> Optional[str]:
    target = f"--target {PY_DEPS_DIR}"
    flags = "--no-cache-dir --disable-pip-version-check -q"
    if (root / "requirements.txt").is_file():
        return f"python3 -m pip install {flags} {target} -r requirements.txt"
    pyproject = root / "pyproject.toml"
    if pyproject.is_file() and re.search(r"^\s*dependencies\s*=\s*\[\s*\S", pyproject.read_text(errors="ignore"), re.M):
        return f"python3 -m pip install {flags} {target} ."
    if (root / "setup.py").is_file():
        return f"python3 -m pip install {flags} {target} ."
    return None


def _node_has_deps(root: Path) -> bool:
    import json

    try:
        pkg = json.loads((root / "package.json").read_text(errors="ignore"))
    except (OSError, ValueError):
        return False
    return bool(pkg.get("dependencies") or pkg.get("devDependencies"))


def _node_script(root: Path, name: str) -> Optional[str]:
    import json

    try:
        scripts = json.loads((root / "package.json").read_text(errors="ignore")).get("scripts", {}) or {}
    except (OSError, ValueError, AttributeError):
        return None
    return scripts.get(name)


def build_attempts(project_type: str, root: Path, detection: Dict) -> List[Attempt]:
    image = detection.get("recommended_image") or "partspilot-runner-python:latest"
    allow_deps = settings.SANDBOX_ALLOW_DEPENDENCY_INSTALL

    if project_type == "python":
        attempts = [Attempt("compile", "Byte-compile every Python file (catches syntax errors), offline",
                            image, "python3 -m compileall -q -x '(\\.pp_deps|\\.venv|node_modules)' .", env=PY_ENV)]
        return attempts

    if project_type in ("node", "hybrid"):
        setup = "npm ci --ignore-scripts --no-audit --no-fund || npm install --ignore-scripts --no-audit --no-fund"
        has_build = bool(_node_script(root, "build"))
        cmd = "npm run build"
        if not has_build:
            return [Attempt("syntax", "No build script; syntax-check top-level JavaScript files", image,
                            "for f in $(find . -maxdepth 2 -name '*.js' -not -path './node_modules/*' | head -n 50); do node --check \"$f\" || exit 1; done",
                            env=NODE_ENV)]
        if _node_has_deps(root) and allow_deps:
            return [Attempt("npm-build", "Install declared dependencies, then run `npm run build` offline", image, cmd,
                            setup_command=setup, env=NODE_ENV, needs_deps=True)]
        return [Attempt("npm-build", "Run `npm run build` offline", image, cmd, env=NODE_ENV)]

    if project_type == "platformio":
        setup = "pio pkg install --silent" if allow_deps else None
        return [Attempt("pio-run", "Install the PlatformIO toolchain and libraries, then compile the firmware offline",
                        image, "pio run --silent" if setup else "pio run", setup_command=setup, env=PIO_ENV,
                        timeout=max(settings.DOCKER_TIMEOUT_SECONDS, 240), needs_deps=bool(setup))]

    if project_type == "arduino":
        return [_arduino_attempt(root, image, allow_deps)]

    return []


# --- Arduino: pick the target board, fix the sketch folder, pre-install known libraries -------------------
ESP32_URL = "https://raw.githubusercontent.com/espressif/arduino-esp32/gh-pages/package_esp32_index.json"
ESP8266_URL = "https://arduino.esp8266.com/stable/package_esp8266com_index.json"
RP2040_URL = "https://github.com/earlephilhower/arduino-pico/releases/download/global/package_rp2040_index.json"

# (pattern in code/README/BOM, board name, FQBN, core to install, extra board index URL). First match wins.
ARDUINO_BOARDS = [
    (r"esp32[\s_-]*c3", "ESP32-C3", "esp32:esp32:esp32c3", "esp32:esp32", ESP32_URL),
    (r"esp32[\s_-]*s3", "ESP32-S3", "esp32:esp32:esp32s3", "esp32:esp32", ESP32_URL),
    (r"esp32[\s_-]*s2", "ESP32-S2", "esp32:esp32:esp32s2", "esp32:esp32", ESP32_URL),
    (r"\besp32\b|esp-wroom-32|\bblemouse\b|\bblekeyboard\b", "ESP32", "esp32:esp32:esp32", "esp32:esp32", ESP32_URL),
    (r"esp8266|nodemcu|wemos\s*d1", "ESP8266", "esp8266:esp8266:nodemcuv2", "esp8266:esp8266", ESP8266_URL),
    (r"rp2040|raspberry\s*pi\s*pico|\bpico\b", "Raspberry Pi Pico", "rp2040:rp2040:rpipico", "rp2040:rp2040", RP2040_URL),
    (r"leonardo|pro\s*micro|atmega\s*32u4", "Arduino Leonardo", "arduino:avr:leonardo", "arduino:avr", None),
    (r"arduino\s*mega|atmega\s*2560", "Arduino Mega", "arduino:avr:mega", "arduino:avr", None),
    (r"arduino\s*nano\b(?!\s*every)", "Arduino Nano", "arduino:avr:nano", "arduino:avr", None),
]
DEFAULT_BOARD = ("Arduino Uno", "arduino:avr:uno", "arduino:avr", None)
ESP32_CLASSIC_CORE = "2.0.17"
ESP32_CLASSIC_BLE_HEADERS = {"BLEServer.h", "BLEDevice.h", "BLEUtils.h", "BLE2902.h", "BLEHIDDevice.h", "BLECharacteristic.h"}
INCLUDE_RE = re.compile(r'^\s*#\s*include\s*[<"]([^>"]+)[>"]', re.M)


def detect_arduino_board(root: Path, sketch: Optional[Path]) -> tuple:
    """Which board the project targets: the sketch first, then the README, then the BOM."""
    texts = []
    if sketch is not None:
        texts.append(sketch.read_text(errors="ignore"))
    for pattern in ("README*", "readme*", "*BOM*", "*bom*"):
        for f in sorted(root.glob(pattern))[:2]:
            if f.is_file():
                texts.append(f.read_text(errors="ignore")[:20000])
    combined = "\n".join(texts)
    for regex, name, fqbn, core, url in ARDUINO_BOARDS:  # most specific board first
        if re.search(regex, combined, re.I):
            return name, fqbn, core, url
    return DEFAULT_BOARD


def _arduino_attempt(root: Path, image: str, allow_deps: bool) -> "Attempt":
    sketches = sorted(root.rglob("*.ino"), key=lambda p: (len(p.parts), p.as_posix()))
    sketch = sketches[0] if sketches else None
    name, fqbn, core, url = detect_arduino_board(root, sketch)
    urls = f" --additional-urls {url}" if url else ""

    sketch_dir = sketch.parent.relative_to(root).as_posix() if sketch else "."
    target = sketch_dir or "."
    prep = ""
    if sketch is not None and sketch.parent.name != sketch.stem:
        # arduino-cli needs the folder to be named after the .ino file; compile a correctly named copy
        target = f"/workspace/.pp_sketch/{sketch.stem}"
        prep = f"rm -rf {target} && mkdir -p {target} && cp -r '{sketch_dir}'/. {target}/ && "

    slow = core != "arduino:avr"
    setup = None
    if allow_deps:
        setup = f"arduino-cli core update-index{urls} && arduino-cli core install {core}{urls}"
    if allow_deps and slow:
        # Non-AVR toolchains are large: install every known library the sketch includes up front, so a missing
        # header doesn't cost another full toolchain download. (AVR sketches keep the install-and-retry behaviour.)
        includes = set()
        for f in [p for p in (sketch.parent.glob("*") if sketch else []) if p.suffix in (".ino", ".h", ".cpp")]:
            includes.update(h.split("/")[-1] for h in INCLUDE_RE.findall(f.read_text(errors="ignore")))
        local = {p.name for p in root.rglob("*.h")}
        libs, git_urls = [], []
        for h in sorted(includes - local):
            for lib in ARDUINO_LIBRARIES.get(h, []):
                (git_urls if lib.startswith("https://") else libs).append(lib)
        if libs:
            setup += " && arduino-cli lib update-index && arduino-cli lib install " + " ".join(f'"{l}"' for l in dict.fromkeys(libs))
        for g in dict.fromkeys(git_urls):
            setup += f" && arduino-cli lib install --git-url {g}"
    env = dict(ARDUINO_ENV)
    env["ARDUINO_LIBRARY_ENABLE_UNSAFE_INSTALL"] = "true"  # allows --git-url for libraries not in the index
    build_flag = ""
    if slow:
        # Big toolchains: keep temp files and build output on the workspace volume, not the small /tmp mount
        env["TMPDIR"] = "/workspace/.pp_tmp"
        prep = "mkdir -p /workspace/.pp_tmp && " + prep
        if setup:
            setup = "mkdir -p /workspace/.pp_tmp && " + setup
        build_flag = f" --build-path /workspace/.pp_build/{sketch.stem if sketch else 'sketch'}"
    return Attempt(
        "arduino-compile",
        f"Install the {name} core" + (" and the sketch's libraries" if slow else "") + f", then compile {sketch.name if sketch else 'the sketch'} for {name}",
        image, f"{prep}arduino-cli compile --fqbn {fqbn}{urls}{build_flag} {target}",
        setup_command=setup, env=env,
        timeout=max(settings.DOCKER_TIMEOUT_SECONDS, 600 if slow else 240), needs_deps=bool(setup),
        setup_timeout=900 if slow else None,
    )


def test_attempts(project_type: str, root: Path, detection: Dict) -> List[Attempt]:
    image = detection.get("recommended_image") or "partspilot-runner-python:latest"
    if project_type == "python":
        return [
            Attempt("pytest", "Run pytest offline", image, "python3 -m pytest -q -rA -p no:cacheprovider", env=PY_ENV),
        ]
    if project_type in ("node", "hybrid"):
        test_script = _node_script(root, "test") or ""
        if not test_script or "no test specified" in test_script:
            return []
        setup = "npm ci --ignore-scripts --no-audit --no-fund || npm install --ignore-scripts --no-audit --no-fund"
        if _node_has_deps(root) and settings.SANDBOX_ALLOW_DEPENDENCY_INSTALL:
            return [Attempt("npm-test", "Install declared dependencies, then run `npm test` offline", image, "npm test",
                            setup_command=setup, env=NODE_ENV, needs_deps=True)]
        return [Attempt("npm-test", "Run `npm test` offline", image, "npm test", env=NODE_ENV)]
    if project_type == "platformio":
        # Firmware tests usually need real hardware; only native (desktop) tests can run in a sandbox.
        ini = (root / "platformio.ini").read_text(errors="ignore") if (root / "platformio.ini").is_file() else ""
        if (root / "test").is_dir() and re.search(r"^\[env:native\]", ini, re.M):
            setup = "pio pkg install -e native --silent" if settings.SANDBOX_ALLOW_DEPENDENCY_INSTALL else None
            return [Attempt("pio-test-native", "Run PlatformIO unit tests in the native environment", image,
                            "pio test -e native", setup_command=setup, env=PIO_ENV, needs_deps=bool(setup))]
        return []
    return []


# Arduino sketches don't declare libraries, so the agent maps a missing header to the library that provides it
ARDUINO_LIBRARIES = {
    "DHT.h": ["DHT sensor library", "Adafruit Unified Sensor"],
    "Servo.h": ["Servo"],
    "Adafruit_BMP280.h": ["Adafruit BMP280 Library", "Adafruit Unified Sensor"],
    "Adafruit_BME280.h": ["Adafruit BME280 Library", "Adafruit Unified Sensor"],
    "Adafruit_SSD1306.h": ["Adafruit SSD1306", "Adafruit GFX Library"],
    "Adafruit_GFX.h": ["Adafruit GFX Library"],
    "Adafruit_NeoPixel.h": ["Adafruit NeoPixel"],
    "LiquidCrystal_I2C.h": ["LiquidCrystal I2C"],
    "LiquidCrystal.h": ["LiquidCrystal"],
    "NewPing.h": ["NewPing"],
    "MFRC522.h": ["MFRC522"],
    "IRremote.h": ["IRremote"],
    "IRremote.hpp": ["IRremote"],
    "OneWire.h": ["OneWire"],
    "DallasTemperature.h": ["DallasTemperature", "OneWire"],
    "RTClib.h": ["RTClib"],
    "TinyGPS++.h": ["TinyGPSPlus"],
    "HX711.h": ["HX711"],
    "FastLED.h": ["FastLED"],
    "AccelStepper.h": ["AccelStepper"],
    "Stepper.h": ["Stepper"],
    "MPU6050.h": ["MPU6050"],
    "RF24.h": ["RF24"],
    "LoRa.h": ["LoRa"],
    "U8g2lib.h": ["U8g2"],
    "BleMouse.h": ["https://github.com/T-vK/ESP32-BLE-Mouse.git"],
    "BleKeyboard.h": ["https://github.com/T-vK/ESP32-BLE-Keyboard.git"],
    "MPU6050_light.h": ["MPU6050_light"],
    "Adafruit_MPU6050.h": ["Adafruit MPU6050", "Adafruit Unified Sensor"],
    "Adafruit_MLX90393.h": ["Adafruit MLX90393"],
    "PubSubClient.h": ["PubSubClient"],
    "ArduinoJson.h": ["ArduinoJson"],
}
MISSING_HEADER_RE = re.compile(r"fatal error: ([\w./+-]+\.h(?:pp)?): No such file or directory")

MISSING_MODULE_RE = re.compile(
    r"ModuleNotFoundError: No module named '([\w.]+)'|ImportError: cannot import name|Cannot find module '([^']+)'"
    r"|Error: Cannot find package|ERR_MODULE_NOT_FOUND",
)
COMMAND_NOT_FOUND_RE = re.compile(r"(?:sh: \d+: |/bin/sh: )?([\w.-]+): (?:command )?not found")


def _alternative_after(attempt: Attempt, root: Path, stage: str) -> Optional[Attempt]:
    """The next strategy to try after `attempt` failed for a recoverable reason."""
    if attempt.name == "pytest":
        return Attempt("unittest", "pytest found no tests; try the standard-library unittest runner",
                       attempt.image, "python3 -m unittest discover -v", env=attempt.env)
    return None


def diagnose(result: ExecutionResult, attempt: Attempt, attempt_no: int, root: Path, stage: str,
             project_type: str) -> Diagnosis:
    output = f"{result.stdout}\n{result.stderr}"
    max_attempts = settings.MAX_STEP_RETRIES + 1

    # unittest finding nothing: exit code 0 on older Pythons, 5 ("NO TESTS RAN") on Python 3.12+
    if attempt.name == "unittest" and re.search(r"Ran 0 tests|NO TESTS RAN", output) and not result.timed_out:
        return Diagnosis("no_tests", "No tests were found by pytest or unittest.")
    if result.succeeded:
        return Diagnosis("success", f"{attempt.description}: succeeded.")

    if "not found locally" in output or "Docker daemon is unavailable" in output or result.error_message in (
        "Docker daemon unavailable",
    ) or (result.error_message or "").startswith("Image not found"):
        return Diagnosis(
            "env_failure",
            "The sandbox runner is not available (Docker not running or runner image not built: "
            "run `make docker-build-runners`). This is an environment problem, not the project's fault.",
        )

    if result.setup_exit_code not in (None, 0) and project_type in ("arduino", "platformio"):
        return Diagnosis(
            "env_failure",
            "The sandbox could not download the board toolchain or libraries for this firmware "
            f"(`{(attempt.setup_command or '')[:160]}`). This is an environment problem, not the project's fault.",
        )
    if result.setup_exit_code not in (None, 0):
        network_errors = ("Could not resolve", "Temporary failure in name resolution", "Network is unreachable",
                          "getaddrinfo", "ENOTFOUND", "EAI_AGAIN", "Connection refused")
        if any(k in output for k in network_errors):
            return Diagnosis("env_failure", "Dependency installation failed because the sandbox had no internet access.")
        return Diagnosis("project_failure",
                         f"Installing the project's declared dependencies failed (`{attempt.setup_command}`).")

    if result.oom_killed:
        return Diagnosis("env_failure", f"The process ran out of memory ({settings.SANDBOX_MAX_MEMORY} limit).")

    if result.timed_out:
        already_retried = attempt.description.endswith("(retry with a longer timeout)")
        if not already_retried and attempt_no < max_attempts and (attempt.timeout or settings.DOCKER_TIMEOUT_SECONDS) < 300:
            longer = Attempt(attempt.name, f"{attempt.description} (retry with a longer timeout)", attempt.image,
                             attempt.command, attempt.setup_command, attempt.env,
                             timeout=min(300, (attempt.timeout or settings.DOCKER_TIMEOUT_SECONDS) * 2),
                             needs_deps=attempt.needs_deps)
            return Diagnosis("retry", "The run timed out; retrying once with a longer time limit.", longer)
        if stage == "BUILD" and project_type in ("arduino", "platformio"):
            return Diagnosis("env_failure", "Downloading the board toolchain and compiling the firmware took longer than "
                                            "the sandbox time limit. This is an environment limit, not the project's fault.")
        return Diagnosis("project_failure", "The run did not finish within the time limit (it may hang).")

    # pytest exit code 5 = no tests collected
    if attempt.name == "pytest" and result.exit_code == 5:
        alt = _alternative_after(attempt, root, stage)
        if alt and attempt_no < max_attempts:
            return Diagnosis("retry", "pytest collected no tests; trying unittest discovery instead.", alt)
        return Diagnosis("no_tests", "No tests were collected.")

    header = MISSING_HEADER_RE.search(output)
    setup_cmd = attempt.setup_command or ""
    if (header and project_type == "arduino" and header.group(1).split("/")[-1] in ESP32_CLASSIC_BLE_HEADERS
            and "core install esp32:esp32 " in setup_cmd + " " and "esp32:esp32@" not in setup_cmd
            and attempt_no < max_attempts):
        # Newer ESP32 cores dropped the classic BLE library that older sketches/libraries (e.g. BleMouse) use
        pinned = setup_cmd.replace("core install esp32:esp32", f"core install esp32:esp32@{ESP32_CLASSIC_CORE}", 1)
        retry = Attempt(attempt.name, f"{attempt.description}, with the ESP32 core {ESP32_CLASSIC_CORE} (classic BLE API)",
                        attempt.image, attempt.command, setup_command=pinned, env=attempt.env, timeout=attempt.timeout,
                        needs_deps=True, setup_timeout=attempt.setup_timeout)
        return Diagnosis("retry", f"`{header.group(1)}` is part of the classic ESP32 BLE library, which the newest ESP32 "
                                  f"core no longer ships; retrying with ESP32 core {ESP32_CLASSIC_CORE}.", retry)
    if header and project_type == "arduino":
        name = header.group(1).split("/")[-1]
        libs = ARDUINO_LIBRARIES.get(name)
        already = attempt.setup_command or ""
        if libs and attempt_no < max_attempts and "lib install" not in already and settings.SANDBOX_ALLOW_DEPENDENCY_INSTALL:
            named = [lib for lib in libs if not lib.startswith("https://")]
            gits = [lib for lib in libs if lib.startswith("https://")]
            quoted = " ".join(f'"{lib}"' for lib in named) or " ".join(gits)
            parts = []
            if named:
                parts.append(f"arduino-cli lib update-index && arduino-cli lib install {' '.join(chr(34) + l + chr(34) for l in named)}")
            parts += [f"arduino-cli lib install --git-url {g}" for g in gits]
            setup = (f"{already} && " if already else "") + " && ".join(parts)
            retry = Attempt(attempt.name, f"{attempt.description}, after installing the library for {name}",
                            attempt.image, attempt.command, setup_command=setup, env=attempt.env,
                            timeout=attempt.timeout, needs_deps=True, setup_timeout=attempt.setup_timeout)
            return Diagnosis("retry", f"Missing header `{name}`: installing the Arduino library {quoted} and retrying.", retry)
        return Diagnosis(
            "project_failure",
            f"The sketch includes `{name}`, but no library providing it could be installed. "
            "Document the required libraries (or use PlatformIO with lib_deps).",
        )

    missing = MISSING_MODULE_RE.search(output)
    if missing and not attempt.needs_deps:
        module = missing.group(1) or missing.group(2) or "a dependency"
        deps_cmd = _python_deps_command(root) if project_type == "python" else None
        if deps_cmd and settings.SANDBOX_ALLOW_DEPENDENCY_INSTALL and attempt_no < max_attempts:
            retry = Attempt(attempt.name, f"{attempt.description}, after installing declared dependencies",
                            attempt.image, attempt.command, setup_command=deps_cmd, env=attempt.env,
                            timeout=attempt.timeout, needs_deps=True)
            return Diagnosis("retry", f"Missing module `{module}`: installing the project's declared dependencies and retrying.", retry)
        if deps_cmd is None and project_type == "python":
            return Diagnosis("project_failure",
                             f"The code imports `{module}`, but the project declares no dependencies "
                             "(no requirements.txt or pyproject dependencies).")
    if missing and attempt.needs_deps:
        module = missing.group(1) or missing.group(2) or "a dependency"
        return Diagnosis("project_failure",
                         f"`{module}` is still missing after installing the declared dependencies, so it is not declared.")

    cnf = COMMAND_NOT_FOUND_RE.search(result.stderr or "")
    if result.exit_code == 127 or (cnf and result.is_env_failure):
        tool = cnf.group(1) if cnf else "a required tool"
        return Diagnosis("env_failure", f"`{tool}` is not available in the sandbox runner image.")

    detail = key_error_line(output)
    return Diagnosis(
        "project_failure",
        f"{attempt.description}: failed with exit code {result.exit_code}." + (f" Error: {detail}" if detail else ""),
    )


ERROR_LINE_RE = re.compile(
    r"(SyntaxError|IndentationError|TypeError|NameError|ImportError|ModuleNotFoundError|AssertionError|"
    r"error:|Error:|FAILED |ERROR |npm ERR!|fatal error)", re.I
)


def key_error_line(output: str) -> str:
    """Picks the most informative error line from build/test output."""
    lines = [l.strip() for l in output.splitlines() if l.strip()]
    for line in lines:
        if line.startswith("FAILED ") or line.startswith("ERROR "):
            return line[:240]
    for line in reversed(lines):
        if ERROR_LINE_RE.search(line) and "[PartsPilot" not in line:
            # Include the file reference above Python syntax errors when present
            return line[:240]
    return ""


def summarize_test_output(output: str) -> str:
    """Pulls the most useful summary line(s) out of test-runner output."""
    lines = [l for l in output.splitlines() if l.strip()]
    keep = [l for l in lines if re.search(r"\d+ (passed|failed|error)|^FAILED|^ERROR|Tests?:|Ran \d+ test|AssertionError|^OK", l)]
    return "\n".join((keep or lines)[-12:])
