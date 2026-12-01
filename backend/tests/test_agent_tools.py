"""Unit tests for the agent's tools: repo handling, claims, BOM comparison, strategy and verdicts."""

from pathlib import Path

import pytest

from app.agents.strategy import Attempt, diagnose
from app.agents.tools import bom as bom_tools
from app.agents.tools import claims as claim_tools
from app.agents.tools.drafting import compute_verdict, memory_hint
from app.agents.tools.repo import find_bom_files, parse_repo_url, search_code
from app.schemas.sandbox import ExecutionResult

SAMPLES = Path(__file__).resolve().parent.parent.parent / "sample_projects"


# ---------------------------------------------------------------- repository URLs


def test_parse_github_urls():
    ref = parse_repo_url("https://github.com/sanskritijain0206-code/PartsPilot.git")
    assert ref.kind == "github" and ref.owner == "sanskritijain0206-code" and ref.name == "PartsPilot"
    assert ref.url == "https://github.com/sanskritijain0206-code/PartsPilot"
    assert parse_repo_url("https://github.com/a/b/").url == "https://github.com/a/b"


@pytest.mark.parametrize("bad", ["", "not a url", "https://gitlab.com/a/b", "file:///etc/passwd", "/etc",
                                 "https://github.com/onlyowner", "sample://../../etc", "sample://does-not-exist"])
def test_parse_rejects_bad_urls(bad):
    with pytest.raises(ValueError):
        parse_repo_url(bad)


def test_parse_sample_url():
    ref = parse_repo_url("sample://good_python_project")
    assert ref.kind == "sample" and ref.local_path.is_dir()


# ---------------------------------------------------------------- claims


README = """# Demo
## Features
- Exports data with `export_csv`
- Converts units via `celsius_to_fahrenheit`
## Install
```bash
pip install -r requirements.txt
npm run start
```
All tests pass.
"""


def test_heuristic_claim_extraction():
    claims = claim_tools.heuristic_extract_claims(README)
    kinds = [c.kind for c in claims]
    assert kinds.count("feature") == 2
    assert kinds.count("setup") == 2
    assert "result" in kinds
    feature = next(c for c in claims if "export_csv" in c.text)
    assert "export_csv" in feature.terms


def test_setup_claim_detects_missing_files(tmp_path):
    claim = claim_tools.Claim(id="C1", text="Setup step: pip install -r requirements.txt", kind="setup",
                              command="pip install -r requirements.txt")
    check = claim_tools.check_setup_claim(claim, tmp_path)
    assert check is not None and check.classification == "VERIFIED"
    (tmp_path / "requirements.txt").write_text("requests\n")
    assert claim_tools.check_setup_claim(claim, tmp_path) is None

    npm = claim_tools.Claim(id="C2", text="Setup step: npm run start", kind="setup", command="npm run start")
    (tmp_path / "package.json").write_text('{"scripts": {"build": "tsc"}}')
    assert "npm script" in claim_tools.check_setup_claim(npm, tmp_path).reason


def test_feature_claim_verification_with_code_search():
    root = SAMPLES / "readme_claims_project"
    present = claim_tools.Claim(id="C1", text="Converts with `celsius_to_fahrenheit`", kind="feature",
                                terms=["celsius_to_fahrenheit"])
    missing = claim_tools.Claim(id="C2", text="Exports with `export_csv`", kind="feature", terms=["export_csv"])
    assert claim_tools.verify_feature_claim(present, root, None).status == "supported"
    result = claim_tools.verify_feature_claim(missing, root, None)
    assert result.status == "unsupported"
    assert result.classification == "VERIFIED"  # zero matches is tool evidence
    assert "0 matches" in result.evidence


def test_result_claim_against_test_status():
    claim = claim_tools.Claim(id="C1", text="All tests pass", kind="result")
    assert claim_tools.check_result_claim(claim, "FAILED", "1 failed").classification == "VERIFIED"
    assert claim_tools.check_result_claim(claim, "PASSED", "") is None


def test_search_code_ignores_readme():
    results = search_code(SAMPLES / "readme_claims_project", ["export_csv"])
    assert results[0].hits == []  # mentioned only in README


# ---------------------------------------------------------------- BOM


def test_bom_parsing_and_comparison_on_sample():
    root = (SAMPLES / "bad_bom_arduino_project").resolve()
    files = find_bom_files(root)
    assert [f.name for f in files] == ["BOM.csv"]
    items, error = bom_tools.parse_bom_file(files[0], root)
    assert error is None
    assert {i.name for i in items} >= {"Dual H-Bridge Motor Controller", "Digital Barometric Pressure Sensor"}
    l298 = next(i for i in items if i.part_number == "L298N")
    assert l298.pin == "9"

    usage = bom_tools.analyze_code_usage(root)
    assert any(p.name == "MOTOR_PWM_PIN" and p.value == "5" for p in usage.pins)
    readme = (root / "README.md").read_text()
    result = bom_tools.compare_bom_with_code(root, items, usage, None, bom_tools.readme_pin_notes(readme))
    titles = " | ".join(f["title"] for f in result.findings)
    assert "BOM part not used in code" in titles and "BMP280" in titles  # BOM -> code
    assert "missing from the BOM: Servo" in titles  # code -> BOM
    assert "Pin mismatch" in titles
    statuses = {r["component_name"]: r["discrepancy_type"] for r in result.records}
    assert statuses["Digital Barometric Pressure Sensor"] == "MISSING_IN_CODE"
    assert statuses["Pull-up resistor"] == "NONE"  # passive part is not expected in code
    assert all(f["classification"] == "VERIFIED" for f in result.findings)


def test_unreadable_and_markdown_boms(tmp_path):
    binary = tmp_path / "BOM.csv"
    binary.write_bytes(b"\x00\x01\x02garbage")
    items, error = bom_tools.parse_bom_file(binary, tmp_path)
    assert items == [] and "not a readable text file" in error

    md = tmp_path / "bom.md"
    md.write_text("| Part | Qty | Pin |\n|---|---|---|\n| HC-SR04 ultrasonic | 1 | D7 |\n| SG90 Servo | 2 | |\n")
    items, error = bom_tools.parse_bom_file(md, tmp_path)
    assert error is None and len(items) == 2 and items[0].pin == "7" and items[1].quantity == 2


def test_readme_hardware_section_fallback():
    items = bom_tools.readme_bom("# X\n## Components\n- 1x DHT22 sensor\n- 2x SG90 servo\n## Usage\n- run it\n")
    assert [i.name for i in items] == ["DHT22 sensor", "SG90 servo"]
    assert items[1].quantity == 2


# ---------------------------------------------------------------- strategy / diagnosis


def _result(exit_code=1, stdout="", stderr="", **kw):
    return ExecutionResult(stage="TEST", exit_code=exit_code, stdout=stdout, stderr=stderr, **kw)


def test_missing_module_triggers_dependency_retry(tmp_path):
    (tmp_path / "requirements.txt").write_text("requests\n")
    attempt = Attempt("pytest", "Run pytest offline", "img", "python3 -m pytest")
    diag = diagnose(_result(stdout="ModuleNotFoundError: No module named 'requests'"), attempt, 1, tmp_path, "TEST", "python")
    assert diag.outcome == "retry"
    assert diag.next_attempt.setup_command.startswith("python3 -m pip install")
    # Still missing after installing declared deps -> the project forgot to declare it
    diag2 = diagnose(_result(stdout="ModuleNotFoundError: No module named 'numpy'"), diag.next_attempt, 2, tmp_path,
                     "TEST", "python")
    assert diag2.outcome == "project_failure" and "not declared" in diag2.reason


def test_undeclared_dependency_is_project_failure(tmp_path):
    attempt = Attempt("pytest", "Run pytest offline", "img", "python3 -m pytest")
    diag = diagnose(_result(stdout="ModuleNotFoundError: No module named 'requests'"), attempt, 1, tmp_path, "TEST", "python")
    assert diag.outcome == "project_failure" and "declares no dependencies" in diag.reason


def test_no_tests_collected_falls_back_to_unittest(tmp_path):
    attempt = Attempt("pytest", "Run pytest offline", "img", "python3 -m pytest")
    diag = diagnose(_result(exit_code=5, stdout="no tests ran"), attempt, 1, tmp_path, "TEST", "python")
    assert diag.outcome == "retry" and diag.next_attempt.name == "unittest"
    final = diagnose(_result(exit_code=0, stderr="Ran 0 tests in 0.000s\n\nOK"), diag.next_attempt, 2, tmp_path, "TEST", "python")
    assert final.outcome == "no_tests"
    py312 = diagnose(_result(exit_code=5, stderr="Ran 0 tests in 0.000s\n\nNO TESTS RAN"), diag.next_attempt, 2, tmp_path,
                     "TEST", "python")
    assert py312.outcome == "no_tests"


def test_environment_failures_are_not_blamed_on_project(tmp_path):
    attempt = Attempt("compile", "Compile", "img", "x")
    missing_image = _result(exit_code=127, stderr="Runner image 'img' not found locally", is_env_failure=True,
                            error_message="Image not found: img")
    assert diagnose(missing_image, attempt, 1, tmp_path, "BUILD", "python").outcome == "env_failure"
    oom = _result(exit_code=137, oom_killed=True, is_env_failure=True)
    assert diagnose(oom, attempt, 1, tmp_path, "BUILD", "python").outcome == "env_failure"


def test_timeout_retries_once_with_longer_limit(tmp_path):
    attempt = Attempt("compile", "Compile", "img", "x", timeout=60)
    diag = diagnose(_result(exit_code=124, timed_out=True, is_env_failure=True), attempt, 1, tmp_path, "BUILD", "python")
    assert diag.outcome == "retry" and diag.next_attempt.timeout == 120
    # Only one longer retry (proposal: retry once, then report), even if more attempts are allowed
    final = diagnose(_result(exit_code=124, timed_out=True, is_env_failure=True), diag.next_attempt, 2, tmp_path,
                     "BUILD", "python")
    assert final.outcome == "project_failure"


# ---------------------------------------------------------------- verdict and memory


def test_verdict_rules():
    assert compute_verdict("SUCCESS", "PASSED", [])[0] == "PASS"
    assert compute_verdict("FAILED", "SKIPPED", [])[0] == "FAIL"
    assert compute_verdict("SUCCESS", "FAILED", [])[0] == "FAIL"
    medium = [{"classification": "VERIFIED", "severity": "MEDIUM"}]
    assert compute_verdict("SUCCESS", "PASSED", medium)[0] == "CONDITIONAL_PASS"
    suggested_high = [{"classification": "SUGGESTED", "severity": "HIGH"}]
    assert compute_verdict("SUCCESS", "PASSED", suggested_high)[0] == "PASS"  # judgement alone never fails a project
    assert compute_verdict("ENV_FAILURE", "SKIPPED", [])[0] == "CONDITIONAL_PASS"


def test_memory_hint_uses_past_decisions():
    past = [
        {"title": "No automated tests", "category": "TEST", "reviewer_status": "REJECTED"},
        {"title": "No automated tests", "category": "TEST", "reviewer_status": "REJECTED"},
    ]
    hint = memory_hint({"title": "No automated tests", "category": "TEST"}, past)
    assert hint and "rejected 2" in hint
    assert memory_hint({"title": "Tests fail", "category": "BUILD"}, past) is None


def test_llm_failure_falls_back_and_is_reported():
    from app.agents.llm import LLMClient, parse_json_loose

    class Boom:
        class models:
            @staticmethod
            def generate_content(**kwargs):
                raise RuntimeError("401 API key not valid")

    llm = LLMClient(max_calls=5)
    llm._client, llm._types = Boom(), __import__("google.genai", fromlist=["types"]).types
    assert llm.generate_json("sys", "prompt") is None
    assert not llm.available  # misconfigured key: stop calling the model
    assert llm.mode.startswith("heuristic (Gemini unavailable")
    # Claims still get extracted heuristically
    claims = claim_tools.llm_extract_claims(llm, README) or claim_tools.heuristic_extract_claims(README)
    assert claims
    assert parse_json_loose('```json\n{"a": 1}\n```') == {"a": 1}


def test_arduino_missing_library_is_installed_and_retried(tmp_path):
    attempt = Attempt("arduino-compile", "Compile sketch", "img", "arduino-cli compile --fqbn arduino:avr:uno sketch",
                      setup_command="arduino-cli core install arduino:avr")
    out = "sketch.ino:1:10: fatal error: DHT.h: No such file or directory"
    diag = diagnose(_result(stdout=out), attempt, 1, tmp_path, "BUILD", "arduino")
    assert diag.outcome == "retry"
    assert 'arduino-cli lib install "DHT sensor library"' in diag.next_attempt.setup_command
    assert diag.next_attempt.setup_command.startswith("arduino-cli core install")
    # Still missing after installing -> report it, don't loop
    again = diagnose(_result(stdout=out), diag.next_attempt, 2, tmp_path, "BUILD", "arduino")
    assert again.outcome == "project_failure"
    unknown = diagnose(_result(stdout="fatal error: MyPrivateLib.h: No such file or directory"), attempt, 1, tmp_path,
                       "BUILD", "arduino")
    assert unknown.outcome == "project_failure" and "MyPrivateLib.h" in unknown.reason


def test_board_without_platformio_is_not_flagged():
    items = bom_tools.readme_bom("## Components\n- 1x Arduino Uno\n- 1x DHT22 sensor\n")
    root = SAMPLES / "arduino_sketch_no_bom"
    usage = bom_tools.analyze_code_usage(root)
    result = bom_tools.compare_bom_with_code(root, items, usage)
    assert not any("Arduino Uno" in f["title"] for f in result.findings)
    assert any(r["component_name"] == "DHT22 sensor" and r["detected_in_code"] for r in result.records)


def test_non_english_readme_claims_are_extracted():
    readme = (SAMPLES / "non_english_readme_project" / "README.md").read_text(encoding="utf-8")
    claims = claim_tools.heuristic_extract_claims(readme)
    assert [c.kind for c in claims] == ["feature", "feature"]
    assert "exportar_pdf" in claims[1].terms


def test_busy_model_retries_then_falls_back(monkeypatch):
    from app.agents import llm as llm_mod
    from app.agents.llm import LLMClient

    monkeypatch.setattr(llm_mod.time, "sleep", lambda s: None)
    monkeypatch.setattr(llm_mod.settings, "LLM_FALLBACK_MODEL", "backup-model")
    calls = []

    class Busy:
        class models:
            @staticmethod
            def generate_content(model, contents, config):
                calls.append(model)
                if model != "backup-model":
                    raise RuntimeError("503 UNAVAILABLE. This model is currently experiencing high demand.")
                class R:
                    text = '{"ok": true}'
                return R()

    llm = LLMClient(max_calls=5)
    llm._client, llm._types = Busy(), __import__("google.genai", fromlist=["types"]).types
    llm.model = "main-model"
    assert llm.generate_json("sys", "prompt") == {"ok": True}
    assert calls == ["main-model", "main-model", "backup-model"]
    assert llm.model == "backup-model" and "backup-model" in llm.mode
