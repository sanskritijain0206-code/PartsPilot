import logging
import time
from pathlib import Path
from typing import Dict, Optional

from app.agents.state import ReviewAgentState
from app.sandbox.detector import BuildStrategyDetector
from app.sandbox.runner import DockerSandboxRunner
from app.schemas.agent import BuildTestReport, NodeExecutionTrace
from app.schemas.sandbox import ExecutionResult

logger = logging.getLogger("partspilot.agents.build_test")


def make_build_test_node(runner: Optional[DockerSandboxRunner] = None):
    """
    Creates the LangGraph node callable for Agent 4: Build and Test Agent.
    Executes repository build and test steps inside isolated Docker sandboxes
    without ever running untrusted code on the host.
    """
    sandbox_runner = runner or DockerSandboxRunner()

    def build_test_node(state: ReviewAgentState) -> Dict:
        start = time.time()
        traces = list(state.traces)

        if state.fatal_error or state.inventory is None:
            return {"traces": traces}

        repo_path = Path(state.repo_path)
        detection = BuildStrategyDetector.detect(repo_path)
        runner_image = detection.recommended_image
        build_cmd = detection.build_command
        test_cmd = detection.test_command

        report = BuildTestReport(
            build_executed=False,
            build_status="SKIPPED",
            test_executed=False,
            test_status="SKIPPED",
        )

        if not state.run_sandbox:
            duration_ms = int((time.time() - start) * 1000)
            traces.append(
                NodeExecutionTrace(
                    node="build_test_agent",
                    status="SKIPPED",
                    duration_ms=duration_ms,
                    summary="Sandbox execution disabled by configuration.",
                )
            )
            return {"build_test_report": report, "traces": traces}

        if not sandbox_runner.is_available:
            duration_ms = int((time.time() - start) * 1000)
            report.is_env_failure = True
            report.error_message = "Docker daemon is not available on host. Container execution cannot proceed."
            traces.append(
                NodeExecutionTrace(
                    node="build_test_agent",
                    status="SKIPPED",
                    duration_ms=duration_ms,
                    summary="Docker daemon unavailable on host; sandbox build/test skipped.",
                    error=report.error_message,
                )
            )
            return {"build_test_report": report, "traces": traces}

        # 1. Execute Build Phase inside sandbox
        build_res: Optional[ExecutionResult] = None
        if build_cmd:
            build_res = sandbox_runner.execute(
                image=runner_image,
                command=build_cmd,
                repo_path=repo_path,
                stage="BUILD",
            )
            report.build_executed = True
            report.build_exit_code = build_res.exit_code
            report.build_stdout = build_res.stdout
            report.build_stderr = build_res.stderr
            report.is_env_failure = build_res.is_env_failure

            if build_res.is_env_failure:
                report.build_status = "ENV_FAILURE"
            elif build_res.exit_code == 0:
                report.build_status = "SUCCESS"
            else:
                report.build_status = "FAILED"
        else:
            report.build_executed = True
            report.build_status = "SUCCESS"
            report.build_stdout = "No explicit build command needed for this project."

        # 2. Execute Test Phase (only if build succeeded or was skipped)
        test_res: Optional[ExecutionResult] = None
        if report.build_status == "SUCCESS" and test_cmd:
            test_res = sandbox_runner.execute(
                image=runner_image,
                command=test_cmd,
                repo_path=repo_path,
                stage="TEST",
            )
            report.test_executed = True
            report.test_exit_code = test_res.exit_code
            report.test_stdout = test_res.stdout
            report.test_stderr = test_res.stderr

            if test_res.is_env_failure:
                report.test_status = "ENV_FAILURE"
                report.is_env_failure = True
            elif test_res.exit_code == 0:
                report.test_status = "PASSED"
            else:
                report.test_status = "FAILED"
        elif not test_cmd:
            report.test_status = "NO_TESTS"

        duration_ms = int((time.time() - start) * 1000)
        report.duration_ms = duration_ms

        summary = f"Build: {report.build_status}; Tests: {report.test_status} ({duration_ms}ms)."
        traces.append(
            NodeExecutionTrace(
                node="build_test_agent",
                status="SUCCESS" if report.build_status != "ENV_FAILURE" else "FAILED",
                duration_ms=duration_ms,
                summary=summary,
            )
        )

        # Update execution_context in state so subsequent nodes have access to fresh logs
        updated_exec = dict(state.execution_context)
        updated_exec.update(
            {
                "build_status": report.build_status,
                "test_status": report.test_status,
                "build_exit_code": report.build_exit_code,
                "test_exit_code": report.test_exit_code,
                "build_stdout": report.build_stdout[:2000],
                "build_stderr": report.build_stderr[:2000],
                "test_stdout": report.test_stdout[:2000],
                "test_stderr": report.test_stderr[:2000],
            }
        )

        return {
            "build_test_report": report,
            "execution_context": updated_exec,
            "traces": traces,
        }

    return build_test_node
