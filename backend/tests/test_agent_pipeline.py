"""
End-to-end tests of the review agent through the API.

Most tests use a scripted fake sandbox so they run without Docker. One test uses the real
Docker sandbox when it is available.
"""

from typing import List

import pytest
from httpx import AsyncClient

from app.agents import context as agent_context
from app.agents import graph as agent_graph
from app.agents.runner import wait_for_review
from app.agents.tools.repo import RepoError
from app.config import settings
from app.sandbox.runner import DockerSandboxRunner
from app.schemas.sandbox import ExecutionResult


class FakeSandbox:
    """Returns scripted results in order and records every call."""

    def __init__(self, results: List[ExecutionResult], available: bool = True):
        self.results = list(results)
        self.calls = []
        self.is_available = available

    def execute(self, **kwargs) -> ExecutionResult:
        self.calls.append(kwargs)
        if self.results:
            res = self.results.pop(0)
        else:
            res = ExecutionResult(stage=kwargs.get("stage", "X"), exit_code=0, stdout="ok")
        res.command = kwargs.get("command")
        res.setup_command = kwargs.get("setup_command")
        return res


def ok(stdout="ok"):
    return ExecutionResult(stage="X", exit_code=0, stdout=stdout)


def fail(stdout="", code=1):
    return ExecutionResult(stage="X", exit_code=code, stdout=stdout)


@pytest.fixture
def agent_on(monkeypatch):
    monkeypatch.setattr(settings, "AGENT_ENABLED", True)


def use_fake_sandbox(monkeypatch, sandbox: FakeSandbox):
    monkeypatch.setattr(agent_context, "DockerSandboxRunner", lambda: sandbox)


async def run_sample(client: AsyncClient, sample: str) -> dict:
    created = await client.post("/api/v1/reviews", json={"repo_url": f"sample://{sample}"})
    assert created.status_code == 201, created.text
    review_id = created.json()["id"]
    await wait_for_review(review_id, timeout=120)
    detail = await client.get(f"/api/v1/reviews/{review_id}")
    assert detail.status_code == 200
    return detail.json()


@pytest.mark.asyncio
async def test_good_project_passes(client, agent_on, monkeypatch):
    sandbox = FakeSandbox([ok(), ok("2 passed in 0.01s")])
    use_fake_sandbox(monkeypatch, sandbox)
    review = await run_sample(client, "good_python_project")

    assert review["status"] == "AWAITING_REVIEWER"
    assert review["build_status"] == "SUCCESS" and review["test_status"] == "PASSED"
    assert review["verdict"] == "PASS"
    assert review["findings"] == []
    steps = [e["step"] for e in review["events"]]
    for step in ("CLONE", "INVENTORY", "PLAN", "CLAIMS", "BUILD", "TEST", "VERIFY", "DRAFT"):
        assert step in steps
    assert [log["stage"] for log in review["logs"]] == ["BUILD", "TEST"]
    assert review["raw_metadata"]["llm_mode"].startswith("heuristic")
    # Sandbox commands for Python always run offline (no setup step needed here)
    assert all(call["setup_command"] is None for call in sandbox.calls)


@pytest.mark.asyncio
async def test_agent_retries_with_dependencies_after_missing_module(client, agent_on, monkeypatch, tmp_path):
    # Build a sample-like project that declares a dependency
    project = tmp_path / "samples" / "needs_deps"
    (project / "tests").mkdir(parents=True)
    (project / "requirements.txt").write_text("requests\n")
    (project / "app.py").write_text("import requests\n")
    (project / "tests" / "test_app.py").write_text("def test_x():\n    import app\n")
    monkeypatch.setattr(settings, "SAMPLE_PROJECTS_DIR", str(tmp_path / "samples"))

    sandbox = FakeSandbox([
        ok(),  # build
        fail("E   ModuleNotFoundError: No module named 'requests'"),  # test attempt 1 (offline)
        ok("1 passed in 0.02s"),  # test attempt 2 (after installing declared deps)
    ])
    use_fake_sandbox(monkeypatch, sandbox)
    review = await run_sample(client, "needs_deps")

    assert review["test_status"] == "PASSED"
    assert sandbox.calls[2]["setup_command"].startswith("python3 -m pip install")
    messages = " ".join(e["message"] for e in review["events"])
    assert "installing the project's declared dependencies and retrying" in messages
    assert len(review["raw_metadata"]["test"]["attempts"]) == 2


@pytest.mark.asyncio
async def test_failing_tests_produce_verified_finding_and_fail_verdict(client, agent_on, monkeypatch):
    sandbox = FakeSandbox([ok(), fail("FAILED tests/test_failing.py::test_always_fails - AssertionError\n1 failed")])
    use_fake_sandbox(monkeypatch, sandbox)
    review = await run_sample(client, "failing_test_project")

    assert review["test_status"] == "FAILED"
    assert review["verdict"] == "FAIL"
    tests_fail = next(f for f in review["findings"] if f["title"] == "Tests fail")
    assert tests_fail["classification"] == "VERIFIED"
    assert "test_always_fails" in tests_fail["evidence"]
    # Every finding has a drafted GitHub issue waiting for approval
    assert {d["finding_id"] for d in review["issue_drafts"]} == {f["id"] for f in review["findings"]}
    assert all(not d["published"] for d in review["issue_drafts"])


@pytest.mark.asyncio
async def test_docker_unavailable_is_flagged_not_blamed(client, agent_on, monkeypatch):
    use_fake_sandbox(monkeypatch, FakeSandbox([], available=False))
    review = await run_sample(client, "good_python_project")

    assert review["status"] == "AWAITING_REVIEWER"
    assert review["build_status"] == "ENV_FAILURE"
    assert review["test_status"] == "SKIPPED"
    assert "Docker is not running" in review["error_message"]
    assert review["verdict"] == "CONDITIONAL_PASS"
    assert not any(f["category"] == "BUILD" for f in review["findings"])


@pytest.mark.asyncio
async def test_firmware_review_compares_bom(client, agent_on, monkeypatch):
    use_fake_sandbox(monkeypatch, FakeSandbox([ok("SUCCESS")]))
    review = await run_sample(client, "bad_bom_arduino_project")

    assert review["project_type"] == "platformio"
    assert review["build_status"] == "SUCCESS"
    assert review["test_status"] == "SKIPPED" or review["test_status"] == "NO_TESTS"
    titles = [f["title"] for f in review["findings"]]
    assert any("Pin mismatch" in t for t in titles)
    assert any("BMP280" in t for t in titles)
    assert any("Servo" in t for t in titles)
    assert {b["discrepancy_type"] for b in review["bom_records"]} >= {"PIN_MISMATCH", "MISSING_IN_CODE", "MISSING_IN_BOM"}


@pytest.mark.asyncio
async def test_private_or_missing_repo_fails_cleanly(client, agent_on, monkeypatch):
    def boom(*args, **kwargs):
        raise RepoError("Repository is private or does not exist. PartsPilot can only review public repositories.")

    monkeypatch.setattr(agent_graph, "clone_repository", boom)
    use_fake_sandbox(monkeypatch, FakeSandbox([]))
    created = await client.post("/api/v1/reviews", json={"repo_url": "https://github.com/someone/secret-repo"})
    review_id = created.json()["id"]
    await wait_for_review(review_id)
    review = (await client.get(f"/api/v1/reviews/{review_id}")).json()
    assert review["status"] == "FAILED"
    assert "private or does not exist" in review["error_message"]

    # A failed review can be re-run
    monkeypatch.setattr(settings, "AGENT_ENABLED", False)
    rerun = await client.post(f"/api/v1/reviews/{review_id}/rerun")
    assert rerun.status_code == 200 and rerun.json()["status"] == "PENDING"


@pytest.mark.asyncio
async def test_reviewer_memory_from_previous_decisions(client, agent_on, monkeypatch):
    use_fake_sandbox(monkeypatch, FakeSandbox([ok(), fail("FAILED x - AssertionError")]))
    first = await run_sample(client, "failing_test_project")
    for f in first["findings"]:
        res = await client.patch(f"/api/v1/findings/{f['id']}", json={"reviewer_status": "REJECTED"})
        assert res.status_code == 200

    use_fake_sandbox(monkeypatch, FakeSandbox([ok(), fail("FAILED x - AssertionError")]))
    second = await run_sample(client, "failing_test_project")
    hints = [f["memory_hint"] for f in second["findings"]]
    assert all(h and "rejected" in h for h in hints)


@pytest.mark.asyncio
async def test_real_docker_sandbox_review(client, agent_on):
    runner = DockerSandboxRunner()
    if not runner.is_available:
        pytest.skip("Docker daemon unavailable")
    try:
        runner._client.images.get("partspilot-runner-python:latest")
    except Exception:
        pytest.skip("partspilot-runner-python image not built")
    review = await run_sample(client, "readme_claims_project")
    assert review["build_status"] == "SUCCESS"
    assert review["test_status"] == "PASSED"
    titles = " | ".join(f["title"] for f in review["findings"])
    assert "export_csv" in titles and "plot_history" in titles
    assert "requirements.txt" in titles
    assert "2 passed" in review["logs"][1]["stdout"]
