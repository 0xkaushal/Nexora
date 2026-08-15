"""
nexora/environment/base.py
--------------------------
Abstract interface for the Nexora Environment.

The Environment is responsible for:
  - tools
  - repositories
  - test execution
  - external systems
  - objective outcomes

It is intentionally separated from the Agent Runtime (AGENTS.md §4).
The agent never touches the host filesystem or shell directly —
all execution goes through the Environment interface.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class EnvironmentResult:
    """
    The result of a single command executed inside the environment.

    This is the observable output that the agent receives — it must
    never expose internal container details.
    """

    stdout: str
    stderr: str
    exit_code: int
    duration_ms: float
    timed_out: bool = False

    @property
    def success(self) -> bool:
        return self.exit_code == 0 and not self.timed_out

    @property
    def combined_output(self) -> str:
        out = self.stdout
        if self.stderr:
            out += f"\n[stderr]\n{self.stderr}"
        out += f"\n[exit code: {self.exit_code}]"
        if self.timed_out:
            out += "\n[TIMED OUT]"
        return out.strip()


class Environment(ABC):
    """
    Abstract base class for all Nexora execution environments.

    Implementations:
        DockerEnvironment  — runs commands inside a Docker container
        LocalEnvironment   — runs commands on the host (dev/test only)

    The agent runtime holds a reference to an Environment and delegates
    all execution through it. The runtime must never call subprocess directly.
    """

    @abstractmethod
    def start(self) -> None:
        """Initialise the environment. Must be called before any execution."""

    @abstractmethod
    def stop(self) -> None:
        """Tear down the environment and release all resources."""

    @abstractmethod
    def run_command(
        self,
        command: str,
        workdir: str | None = None,
        timeout: float = 30.0,
    ) -> EnvironmentResult:
        """
        Execute a shell command inside the environment.

        Args:
            command:  Shell command string.
            workdir:  Working directory inside the environment.
                      Defaults to the repository root.
            timeout:  Maximum execution time in seconds.

        Returns:
            EnvironmentResult with stdout, stderr, exit_code, duration.
        """

    @abstractmethod
    def read_file(self, path: str) -> str:
        """
        Read a file from inside the environment.

        Args:
            path: Path relative to the repository root.

        Returns:
            File contents as a string.

        Raises:
            FileNotFoundError if the path does not exist.
        """

    @abstractmethod
    def write_file(self, path: str, content: str) -> None:
        """
        Write content to a file inside the environment.

        Args:
            path:    Path relative to the repository root.
            content: Text content to write.
        """

    @abstractmethod
    def is_running(self) -> bool:
        """Return True if the environment is active and ready."""

    def __enter__(self) -> "Environment":
        self.start()
        return self

    def __exit__(self, *_: object) -> None:
        self.stop()
