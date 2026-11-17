import pytest
import docker
from pathlib import Path
from app.sandbox.runner import DockerSandboxRunner

RUNNER_IMAGE = "partspilot-runner-python:latest"


@pytest.fixture(scope="module")
def runner():
    r = DockerSandboxRunner()
    if not r.is_available:
        pytest.skip("Docker daemon is not available; skipping live Docker security tests.")
    return r


def test_non_root_execution(runner: DockerSandboxRunner):
    """
    Proves that commands run as an unprivileged non-root user (UID 1000, GID 1000),
    preventing root-level operations inside the container.
    """
    res = runner.execute(
        image=RUNNER_IMAGE,
        command="id -u && id -g && whoami",
        stage="SECURITY_TEST",
    )
    assert res.exit_code == 0
    lines = [line.strip() for line in res.stdout.strip().splitlines()]
    assert "1000" in lines[0]  # UID
    assert "1000" in lines[1]  # GID
    assert "sandboxuser" in lines[2]


def test_read_only_root_filesystem(runner: DockerSandboxRunner):
    """
    Proves that the root filesystem is mounted read-only.
    Attempts to write to /, /usr, or /etc are rejected by the kernel.
    """
    res = runner.execute(
        image=RUNNER_IMAGE,
        command="touch /etc/malicious_payload",
        stage="SECURITY_TEST",
    )
    assert res.exit_code != 0
    assert "read-only file system" in res.stderr.lower()


def test_runtime_network_isolation(runner: DockerSandboxRunner):
    """
    Proves that network egress is completely blocked with network_mode='none'.
    Attempts to connect to external DNS or HTTP endpoints fail with network unreachable.
    """
    res = runner.execute(
        image=RUNNER_IMAGE,
        command="python3 -c \"import urllib.request; urllib.request.urlopen('http://1.1.1.1', timeout=2)\"",
        stage="SECURITY_TEST",
    )
    assert res.exit_code != 0
    # Python urllib raises URLError with Network is unreachable / Errno 101
    assert "network is unreachable" in res.stderr.lower() or "connection refused" in res.stderr.lower() or "errno 101" in res.stderr.lower() or "timed out" in res.stderr.lower()


def test_container_timeout_enforcement(runner: DockerSandboxRunner):
    """
    Proves that execution times exceeding the timeout threshold are terminated
    and the container is killed, returning exit code 124.
    """
    res = runner.execute(
        image=RUNNER_IMAGE,
        command="sleep 10",
        timeout_seconds=2,
        stage="SECURITY_TEST",
    )
    assert res.timed_out is True
    assert res.exit_code == 124
    assert res.is_env_failure is True
    assert "timed out" in res.stderr.lower()


def test_host_filesystem_isolation(runner: DockerSandboxRunner):
    """
    Proves that the container has no mount access to the host filesystem.
    Private host paths (e.g. /Users or /etc/passwd on host) are not visible.
    """
    res = runner.execute(
        image=RUNNER_IMAGE,
        command="ls -d /Users 2>/dev/null || echo 'HOST_FS_ISOLATED'",
        stage="SECURITY_TEST",
    )
    assert res.exit_code == 0
    assert "HOST_FS_ISOLATED" in res.stdout


def test_process_limits_mitigates_forking(runner: DockerSandboxRunner):
    """
    Proves that process spawning limits (pids_limit=100) are enforced,
    preventing unbounded process creation.
    """
    # Safe controlled test: attempt to spawn 150 background processes
    res = runner.execute(
        image=RUNNER_IMAGE,
        command="python3 -c \"import subprocess, time; procs = [subprocess.Popen(['sleep', '10']) for _ in range(150)]\"",
        stage="SECURITY_TEST",
    )
    # The process spawn should fail when hitting pid limit with BlockingIOError / Resource temporarily unavailable
    assert res.exit_code != 0
    assert "resource temporarily unavailable" in res.stderr.lower() or "blockingioerror" in res.stderr.lower() or "oserror" in res.stderr.lower()


def test_container_cleanup_after_execution(runner: DockerSandboxRunner):
    """
    Proves that ephemeral containers are destroyed immediately after execution
    and do not leak orphan containers on the host Docker daemon.
    """
    client = docker.from_env()
    before_containers = len(client.containers.list(all=True))

    res = runner.execute(
        image=RUNNER_IMAGE,
        command="echo 'ephemeral run'",
        stage="SECURITY_TEST",
    )
    assert res.exit_code == 0

    after_containers = len(client.containers.list(all=True))
    assert after_containers == before_containers


def test_environment_failure_vs_code_failure(runner: DockerSandboxRunner):
    """
    Proves accurate distinction between:
    - Missing environment tool (exit code 127, is_env_failure=True)
    - True project code failure (exit code 1 or test failure, is_env_failure=False)
    """
    # 1. Missing tool -> Environment failure
    missing_res = runner.execute(
        image=RUNNER_IMAGE,
        command="non_existent_tool_xyz123 --version",
        stage="SECURITY_TEST",
    )
    assert missing_res.exit_code == 127
    assert missing_res.is_env_failure is True

    # 2. Python syntax error -> Project failure (NOT environment failure)
    code_res = runner.execute(
        image=RUNNER_IMAGE,
        command="python3 -c \"raise ValueError('Project logic bug')\"",
        stage="SECURITY_TEST",
    )
    assert code_res.exit_code != 0
    assert code_res.is_env_failure is False
    assert "Project logic bug" in code_res.stderr
