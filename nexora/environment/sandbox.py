"""
nexora/environment/sandbox.py
------------------------------
Command allowlist and safety rules for the Docker environment.

The agent should operate with the minimum privileges required (AGENTS.md §24).
Commands that could destroy data, exfiltrate credentials, or escape the
sandbox are blocked before they reach the container.
"""

from __future__ import annotations

import re
import logging

logger = logging.getLogger(__name__)


class SandboxViolation(Exception):
    """Raised when a command violates sandbox policy."""


# ---------------------------------------------------------------------------
# Blocked patterns — commands that must never run inside the sandbox
# ---------------------------------------------------------------------------

_BLOCKED_PATTERNS: list[re.Pattern[str]] = [
    # Destructive filesystem ops
    re.compile(r"\brm\s+-rf\s+/"),
    re.compile(r"\bmkfs\b"),
    re.compile(r"\bdd\b.*of=/dev"),
    re.compile(r"\bshred\b"),

    # Network exfiltration
    re.compile(r"\bcurl\b.*\|\s*bash"),
    re.compile(r"\bwget\b.*\|\s*bash"),
    re.compile(r"\bnc\b.*-e"),               # netcat reverse shell

    # Privilege escalation
    re.compile(r"\bsudo\b"),
    re.compile(r"\bsu\s+-"),
    re.compile(r"\bchmod\s+[0-9]*7[0-9]*\s+/"),

    # Container escape
    re.compile(r"\bdocker\b"),
    re.compile(r"\bnsenter\b"),
    re.compile(r"\bchroot\b"),
    re.compile(r"/proc/self/exe"),

    # Credential access
    re.compile(r"\bcat\b.*/etc/shadow"),
    re.compile(r"\bcat\b.*/etc/passwd"),
    re.compile(r"AWS_SECRET|AWS_ACCESS_KEY|OPENAI_API_KEY"),
]

# ---------------------------------------------------------------------------
# Allowed command prefixes — explicit allowlist
# ---------------------------------------------------------------------------

_ALLOWED_PREFIXES: tuple[str, ...] = (
    # Python
    "python", "python3", "pip", "pip3", "pytest",
    # Git (read-only + staging)
    "git diff", "git status", "git log", "git show",
    "git add", "git commit", "git stash",
    # File ops
    "ls", "cat", "head", "tail", "find", "grep", "rg",
    "mkdir", "cp", "mv", "touch", "echo",
    # Build / test
    "make", "npm", "yarn", "cargo", "go test", "go build",
    # Shell utilities
    "cd", "pwd", "env", "which", "whoami", "date",
    "wc", "sort", "uniq", "awk", "sed", "cut",
)


class Sandbox:
    """
    Enforces command safety policy before execution.

    Usage:
        sandbox = Sandbox()
        sandbox.check(command)   # raises SandboxViolation if blocked
    """

    def __init__(self, strict: bool = True) -> None:
        """
        Args:
            strict: If True, only explicitly allowed prefixes are permitted.
                    If False, only explicitly blocked patterns are rejected.
                    Default True for production use.
        """
        self.strict = strict

    def check(self, command: str) -> None:
        """
        Validate a command against sandbox policy.

        Raises:
            SandboxViolation if the command is not permitted.
        """
        cmd = command.strip()

        # Always check blocked patterns regardless of strict mode
        for pattern in _BLOCKED_PATTERNS:
            if pattern.search(cmd):
                raise SandboxViolation(
                    f"Command blocked by sandbox policy: '{cmd}' "
                    f"matches pattern '{pattern.pattern}'"
                )

        if self.strict:
            allowed = any(
                cmd == prefix or cmd.startswith(prefix + " ") or cmd.startswith(prefix + "\n")
                for prefix in _ALLOWED_PREFIXES
            )
            if not allowed:
                raise SandboxViolation(
                    f"Command not in allowlist: '{cmd}'. "
                    f"Only these prefixes are permitted: {_ALLOWED_PREFIXES}"
                )

        logger.debug("Sandbox: allowed command: %s", cmd[:80])
