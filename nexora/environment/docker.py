"""
nexora/environment/docker.py
-----------------------------
DockerEnvironment — runs all agent tool calls inside an isolated
Docker container with the target repository mounted read-write.

Responsibilities (AGENTS.md §4 — Environment):
  - Spin up a container with the repo mounted
  - Execute commands inside the container
  - Read/write files inside the container
  - Tear down the container after the episode completes
  - Enforce sandbox safety policy (AGENTS.md §24)

The agent runtime never calls subprocess directly.
All execution is delegated here.
"""

from __future__ import annotations

import logging
import time
import uuid
from pathlib import Path

import docker
import docker.errors
from docker.models.containers import Container

from nexora.environment.base import Environment, EnvironmentResult
from nexora.environment.repository import Repository
from nexora.environment.sandbox import Sandbox, SandboxViolation

logger = logging.getLogger(__name__)

# The Docker image used for sandboxed execution.
# Must have Python + pytest available.
DEFAULT_IMAGE = "python:3.11-slim"

# Path inside every container where the repo is mounted.
CONTAINER_WORKSPACE = "/workspace"

# Hard cap on output to prevent context overflow
MAX_OUTPUT_BYTES = 8_000


def _truncate(text: str) -> str:
    if len(text) <= MAX_OUTPUT_BYTES:
        return text
    half = MAX_OUTPUT_BYTES // 2
    return text[:half] + "\n\n... [truncated] ...\n\n" + text[-half:]


class DockerEnvironment(Environment):
    """
    Runs agent tool calls inside an isolated Docker container.

    Usage:
        repo = Repository("/path/to/project")
        env = DockerEnvironment(repo)

        with env:
            result = env.run_command("python -m pytest tests/ -v")
            print(result.combined_output)

    Or manually:
        env.start()
        env.run_command("ls")
        env.stop()
    """

    def __init__(
        self,
        repository: Repository,
        image: str = DEFAULT_IMAGE,
        sandbox: Sandbox | None = None,
        container_name: str | None = None,
        memory_limit: str = "512m",
        cpu_quota: int = 50000,   # 50% of one CPU
        network_mode: str = "none",  # no network by default — AGENTS.md §24
    ) -> None:
        self.repository = repository
        self.image = image
        self.sandbox = sandbox or Sandbox(strict=False)  # non-strict by default
        self.container_name = container_name or f"nexora-{uuid.uuid4().hex[:8]}"
        self.memory_limit = memory_limit
        self.cpu_quota = cpu_quota
        self.network_mode = network_mode

        self._client: docker.DockerClient | None = None
        self._container: Container | None = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self) -> None:
        """Start the Docker container with the repo mounted."""
        logger.info(
            "DockerEnvironment: starting container '%s' from image '%s'",
            self.container_name, self.image,
        )

        try:
            self._client = docker.from_env()
        except docker.errors.DockerException as e:
            raise RuntimeError(
                "Docker is not running or not accessible. "
                "Please start Docker Desktop and try again."
            ) from e

        # Pull image if not present (silent)
        try:
            self._client.images.get(self.image)
        except docker.errors.ImageNotFound:
            logger.info("DockerEnvironment: pulling image '%s'...", self.image)
            self._client.images.pull(self.image)

        self._container = self._client.containers.run(
            image=self.image,
            name=self.container_name,
            command="sleep infinity",   # keep alive
            detach=True,
            remove=False,
            volumes={
                self.repository.mount_path: {
                    "bind": f"{CONTAINER_WORKSPACE}/{self.repository.name}",
                    "mode": "rw",
                }
            },
            working_dir=f"{CONTAINER_WORKSPACE}/{self.repository.name}",
            mem_limit=self.memory_limit,
            cpu_quota=self.cpu_quota,
            network_mode=self.network_mode,
            # Security: drop all capabilities, no new privileges
            cap_drop=["ALL"],
            security_opt=["no-new-privileges:true"],
        )

        logger.info(
            "DockerEnvironment: container '%s' started (id=%s)",
            self.container_name, self._container.short_id,
        )

    def stop(self) -> None:
        """Stop and remove the container."""
        if self._container is None:
            return
        try:
            self._container.stop(timeout=5)
            self._container.remove(force=True)
            logger.info(
                "DockerEnvironment: container '%s' stopped and removed",
                self.container_name,
            )
        except docker.errors.NotFound:
            pass
        except Exception as e:
            logger.warning("DockerEnvironment: error stopping container: %s", e)
        finally:
            self._container = None

    def is_running(self) -> bool:
        if self._container is None:
            return False
        try:
            self._container.reload()
            return self._container.status == "running"
        except docker.errors.NotFound:
            return False

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------

    def run_command(
        self,
        command: str,
        workdir: str | None = None,
        timeout: float = 30.0,
    ) -> EnvironmentResult:
        """Execute a shell command inside the container."""
        self._assert_running()

        # Safety check
        try:
            self.sandbox.check(command)
        except SandboxViolation as e:
            return EnvironmentResult(
                stdout="",
                stderr=str(e),
                exit_code=126,  # convention: permission denied
                duration_ms=0.0,
            )

        workdir = workdir or f"{CONTAINER_WORKSPACE}/{self.repository.name}"

        start = time.monotonic()
        timed_out = False

        try:
            exit_code, output = self._container.exec_run(  # type: ignore[union-attr]
                cmd=["bash", "-c", command],
                workdir=workdir,
                demux=True,
                timeout=timeout,
            )

            stdout = output[0].decode("utf-8", errors="replace") if output[0] else ""
            stderr = output[1].decode("utf-8", errors="replace") if output[1] else ""

        except Exception as e:
            if "timed out" in str(e).lower() or "timeout" in str(e).lower():
                timed_out = True
                stdout, stderr, exit_code = "", f"Command timed out after {timeout}s", 124
            else:
                stdout, stderr, exit_code = "", str(e), 1

        duration_ms = (time.monotonic() - start) * 1000

        return EnvironmentResult(
            stdout=_truncate(stdout),
            stderr=_truncate(stderr),
            exit_code=exit_code,
            duration_ms=duration_ms,
            timed_out=timed_out,
        )

    def read_file(self, path: str) -> str:
        """Read a file from inside the container."""
        self._assert_running()

        # Resolve path relative to repo workdir if not absolute
        if not path.startswith("/"):
            full_path = f"{CONTAINER_WORKSPACE}/{self.repository.name}/{path}"
        else:
            full_path = path

        result = self.run_command(f"cat {full_path}", timeout=10.0)

        if not result.success:
            raise FileNotFoundError(
                f"File not found inside container: {path} "
                f"(exit code {result.exit_code})"
            )

        return result.stdout

    def write_file(self, path: str, content: str) -> None:
        """Write content to a file inside the container."""
        self._assert_running()

        if not path.startswith("/"):
            full_path = f"{CONTAINER_WORKSPACE}/{self.repository.name}/{path}"
        else:
            full_path = path

        # Ensure parent directory exists
        parent = str(Path(full_path).parent)
        self.run_command(f"mkdir -p {parent}", timeout=10.0)

        # Write via python to avoid shell escaping issues with arbitrary content
        escaped = content.replace("\\", "\\\\").replace("'", "\\'")
        result = self.run_command(
            f"python3 -c $'import pathlib; pathlib.Path(\"{full_path}\").write_text('''{escaped}''')'",
            timeout=10.0,
        )

        # Fallback: use tee
        if not result.success:
            import base64
            encoded = base64.b64encode(content.encode()).decode()
            self.run_command(
                f"echo {encoded} | base64 -d > {full_path}",
                timeout=10.0,
            )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _assert_running(self) -> None:
        if not self.is_running():
            raise RuntimeError(
                "DockerEnvironment is not running. Call start() first."
            )

    def __repr__(self) -> str:
        status = "running" if self.is_running() else "stopped"
        return (
            f"DockerEnvironment("
            f"container={self.container_name}, "
            f"image={self.image}, "
            f"repo={self.repository.name}, "
            f"status={status})"
        )
