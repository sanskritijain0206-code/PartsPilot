import io
import tarfile
import time
import logging
from pathlib import Path
from typing import Optional, Dict, Any

import docker
from docker.errors import DockerException, ImageNotFound, APIError
import requests.exceptions

from app.config import settings
from app.schemas.sandbox import ExecutionResult

logger = logging.getLogger("partspilot.sandbox")


class DockerSandboxRunner:
    """
    Executes untrusted repository code in hardened, isolated Docker containers.
    Zero-trust perimeter:
      - Network mode: none (no internet or local LAN egress)
      - Read-only root filesystem (read_only=True)
      - Ephemeral Docker volume for /workspace (NO host directories mounted)
      - Non-root user (1000:1000)
      - Dropped capabilities (ALL) + no-new-privileges
      - Hard CPU (2.0), Memory (2 GB), and PID (100) limits
      - Enforced timeout with reliable container and volume cleanup
    """

    def __init__(self):
        self._client: Optional[docker.DockerClient] = None
        self._init_client()

    def _init_client(self) -> None:
        try:
            self._client = docker.from_env()
        except DockerException as e:
            logger.warning(f"Docker daemon unreachable: {e}")
            self._client = None

    @property
    def is_available(self) -> bool:
        if self._client is None:
            self._init_client()
        if self._client is None:
            return False
        try:
            return bool(self._client.ping())
        except Exception:
            return False

    def create_tar_archive(self, source_dir: Path) -> io.BytesIO:
        """
        Packs directory contents into an in-memory tar archive.
        Ensures files are placed under the root of the archive so they
        extract cleanly into /workspace.
        """
        source_dir = Path(source_dir).resolve()
        tar_buffer = io.BytesIO()

        with tarfile.open(fileobj=tar_buffer, mode="w") as tar:
            for item in source_dir.iterdir():
                # Skip version control metadata, caches, and dangerous files
                if item.name in [".git", "__pycache__", ".venv", "node_modules", ".pytest_cache"]:
                    continue
                tar.add(str(item), arcname=item.name)

        tar_buffer.seek(0)
        return tar_buffer

    def execute(
        self,
        image: str,
        command: str,
        repo_path: Optional[Path] = None,
        timeout_seconds: Optional[int] = None,
        stage: str = "EXECUTION",
    ) -> ExecutionResult:
        """
        Executes a command inside a secured, network-isolated container.
        """
        if not self.is_available:
            return ExecutionResult(
                stage=stage,
                exit_code=-1,
                stdout="",
                stderr="Docker daemon is unavailable or not running on host.",
                duration_ms=0,
                is_env_failure=True,
                error_message="Docker daemon unavailable",
            )

        timeout = timeout_seconds or settings.DOCKER_TIMEOUT_SECONDS
        container = None
        workspace_volume = None
        start_time = time.time()
        timed_out = False
        oom_killed = False

        mem_limit = settings.SANDBOX_MAX_MEMORY
        nano_cpus = int(settings.SANDBOX_MAX_CPUS * 1e9)

        # Temporary filesystems:
        # /tmp & /home/sandboxuser: scratchpads for python/node caches (noexec)
        tmpfs_config = {
            "/tmp": "rw,noexec,nosuid,size=128m",
            "/home/sandboxuser": "rw,noexec,nosuid,size=128m",
            "/home/node": "rw,noexec,nosuid,size=128m",
        }

        # Sanitized container environment variables (NEVER leak host secrets)
        container_env = {
            "PYTHONUNBUFFERED": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONPATH": "/workspace",
            "CI": "true",
            "NODE_ENV": "test",
            "HOME": "/tmp",
            "PATH": "/usr/local/bin:/usr/bin:/bin",
        }

        try:
            # 1. Create ephemeral Docker volume for isolated /workspace (no host directory mounted)
            workspace_volume = self._client.volumes.create(labels={"partspilot": "sandbox"})

            # 2. Inject repo files into the ephemeral volume via a temporary helper container
            if repo_path and Path(repo_path).exists():
                tar_archive = self.create_tar_archive(Path(repo_path))
                helper = self._client.containers.create(
                    image=image,
                    command=["sh", "-c", "chown -R 1000:1000 /workspace && chmod -R u+rwX /workspace"],
                    volumes={workspace_volume.name: {"bind": "/workspace", "mode": "rw"}},
                    user="0:0",
                )
                try:
                    helper.put_archive("/workspace", tar_archive)
                    helper.start()
                    helper.wait(timeout=10)
                finally:
                    helper.remove(force=True)

            # 3. Create the hardened execution container
            container = self._client.containers.create(
                image=image,
                command=["sh", "-c", command],
                working_dir="/workspace",
                network_mode="none",                # Complete network block
                read_only=True,                     # Read-only root filesystem
                user="1000:1000",                   # Non-root user
                cap_drop=["ALL"],                   # Drop all Linux capabilities
                security_opt=["no-new-privileges:true"],
                pids_limit=100,                     # Fork-bomb protection
                mem_limit=mem_limit,                # RAM limit
                memswap_limit=mem_limit,            # Swap limit
                nano_cpus=nano_cpus,                # CPU limit
                tmpfs=tmpfs_config,                 # In-memory ephemeral mounts
                volumes={workspace_volume.name: {"bind": "/workspace", "mode": "rw"}},
                environment=container_env,
                detach=True,
            )

            # 4. Start execution
            container.start()

            # 5. Wait for exit or timeout
            try:
                wait_result = container.wait(timeout=timeout)
                exit_code = wait_result.get("StatusCode", 1)
            except (requests.exceptions.ReadTimeout, requests.exceptions.ConnectionError):
                timed_out = True
                exit_code = 124  # Standard timeout exit code
                try:
                    container.kill()
                except Exception as kill_err:
                    logger.debug(f"Error killing timed out container: {kill_err}")

            duration_ms = int((time.time() - start_time) * 1000)

            # 6. Extract inspection metrics
            try:
                container.reload()
                container_state = container.attrs.get("State", {})
                oom_killed = bool(container_state.get("OOMKilled", False))
            except Exception:
                pass

            # 7. Capture stdout and stderr
            try:
                stdout_logs = container.logs(stdout=True, stderr=False).decode("utf-8", errors="replace")
                stderr_logs = container.logs(stdout=False, stderr=True).decode("utf-8", errors="replace")
            except Exception as log_err:
                stdout_logs = ""
                stderr_logs = f"Failed to retrieve logs: {str(log_err)}"

            if timed_out:
                stderr_logs = f"{stderr_logs}\n[PartsPilot Sandbox] Process timed out after {timeout} seconds.".strip()

            if oom_killed:
                stderr_logs = f"{stderr_logs}\n[PartsPilot Sandbox] Process killed due to Out Of Memory (OOM).".strip()

            # 8. Classify failure type:
            is_env_failure = False
            if exit_code in [126, 127] or oom_killed or timed_out:
                is_env_failure = True
            elif "command not found" in stderr_logs.lower() or "no such file or directory" in stderr_logs.lower():
                if "sh: " in stderr_logs.lower() or "/bin/sh: " in stderr_logs.lower():
                    is_env_failure = True

            return ExecutionResult(
                stage=stage,
                exit_code=exit_code,
                stdout=stdout_logs,
                stderr=stderr_logs,
                duration_ms=duration_ms,
                is_env_failure=is_env_failure,
                timed_out=timed_out,
                oom_killed=oom_killed,
                error_message="Execution timed out" if timed_out else ("OOM killed" if oom_killed else None),
            )

        except ImageNotFound as e:
            return ExecutionResult(
                stage=stage,
                exit_code=127,
                stdout="",
                stderr=f"Runner image '{image}' not found locally: {str(e)}",
                duration_ms=int((time.time() - start_time) * 1000),
                is_env_failure=True,
                error_message=f"Image not found: {image}",
            )
        except APIError as e:
            return ExecutionResult(
                stage=stage,
                exit_code=-1,
                stdout="",
                stderr=f"Docker API error during execution: {str(e)}",
                duration_ms=int((time.time() - start_time) * 1000),
                is_env_failure=True,
                error_message=str(e),
            )
        except Exception as e:
            return ExecutionResult(
                stage=stage,
                exit_code=-1,
                stdout="",
                stderr=f"Unexpected error in sandbox runner: {str(e)}",
                duration_ms=int((time.time() - start_time) * 1000),
                is_env_failure=True,
                error_message=str(e),
            )
        finally:
            # 9. Unconditionally destroy container and volume
            if container is not None:
                try:
                    container.remove(force=True)
                except Exception as cleanup_err:
                    logger.debug(f"Error removing container: {cleanup_err}")
            if workspace_volume is not None:
                try:
                    workspace_volume.remove(force=True)
                except Exception as vol_cleanup_err:
                    logger.debug(f"Error removing volume: {vol_cleanup_err}")
