"""
nexora.tools.implementations
-----------------------------
All Phase 2 core tools.

Tools implemented here:
    ReadFileTool        — read a file from disk
    WriteFileTool       — write/overwrite a file on disk
    RunCommandTool      — run a shell command with timeout
    SearchCodeTool      — search for a pattern in source files (grep-style)
    RunTestsTool        — run pytest and return results
    GitDiffTool         — show git diff
    GitStatusTool       — show git status
"""

from __future__ import annotations

import os
import subprocess
import re
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import BaseModel, Field

from nexora.tools.base import BaseTool, Permission

if TYPE_CHECKING:
    from nexora.environment.base import Environment

# ---------------------------------------------------------------------------
# Safety: cap output so the LLM context doesn't overflow
# ---------------------------------------------------------------------------
MAX_OUTPUT_CHARS = 8_000


def _truncate(text: str) -> str:
    if len(text) <= MAX_OUTPUT_CHARS:
        return text
    half = MAX_OUTPUT_CHARS // 2
    return text[:half] + "\n\n... [truncated] ...\n\n" + text[-half:]


# ---------------------------------------------------------------------------
# 1. ReadFileTool
# ---------------------------------------------------------------------------


class ReadFileTool(BaseTool):
    name = "read_file"
    description = (
        "Read the contents of a file from disk. "
        "Provide the absolute or relative path to the file."
    )
    permissions = [Permission.READ_FILE]
    timeout_seconds = 10.0

    class InputSchema(BaseModel):
        path: str = Field(..., description="Path to the file to read.")
        start_line: int = Field(default=1, description="First line to read (1-indexed).")
        end_line: int | None = Field(default=None, description="Last line to read (inclusive). None = read to end.")

    def _run(self, input: InputSchema, _environment: "Environment | None" = None) -> str:  # type: ignore[override]
        # Delegate to environment if available (Phase 3 Docker sandbox)
        if _environment is not None:
            raw = _environment.read_file(input.path)
            lines = raw.splitlines()
            start = max(0, input.start_line - 1)
            end = input.end_line if input.end_line is not None else len(lines)
            selected = lines[start:end]
            numbered = "\n".join(f"{start + i + 1}: {line}" for i, line in enumerate(selected))
            return _truncate(numbered)

        p = Path(input.path)
        if not p.exists():
            raise FileNotFoundError(f"File not found: {input.path}")
        if not p.is_file():
            raise ValueError(f"Path is not a file: {input.path}")

        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        start = max(0, input.start_line - 1)
        end = input.end_line if input.end_line is not None else len(lines)
        selected = lines[start:end]

        numbered = "\n".join(f"{start + i + 1}: {line}" for i, line in enumerate(selected))
        return _truncate(numbered)


# ---------------------------------------------------------------------------
# 2. WriteFileTool
# ---------------------------------------------------------------------------


class WriteFileTool(BaseTool):
    name = "write_file"
    description = (
        "Write content to a file on disk. Creates the file if it does not exist. "
        "Overwrites existing content."
    )
    permissions = [Permission.WRITE_FILE]
    timeout_seconds = 10.0

    class InputSchema(BaseModel):
        path: str = Field(..., description="Path to write to.")
        content: str = Field(..., description="Content to write.")

    def _run(self, input: InputSchema, _environment: "Environment | None" = None) -> str:  # type: ignore[override]
        # Delegate to environment if available (Phase 3 Docker sandbox)
        if _environment is not None:
            _environment.write_file(input.path, input.content)
            return f"Written {len(input.content)} characters to {input.path}"

        p = Path(input.path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(input.content, encoding="utf-8")
        return f"Written {len(input.content)} characters to {input.path}"


# ---------------------------------------------------------------------------
# 3. RunCommandTool
# ---------------------------------------------------------------------------


class RunCommandTool(BaseTool):
    name = "run_command"
    description = (
        "Run a shell command and return stdout + stderr. "
        "Use for any terminal operation: ls, cat, pip install, etc. "
        "Avoid destructive commands."
    )
    permissions = [Permission.EXECUTE_COMMAND]
    timeout_seconds = 60.0

    class InputSchema(BaseModel):
        command: str = Field(..., description="Shell command to execute.")
        working_dir: str | None = Field(
            default=None,
            description="Directory to run the command in. Defaults to current directory.",
        )
        timeout: float = Field(
            default=30.0,
            description="Timeout in seconds. Max 60.",
            ge=1.0,
            le=60.0,
        )

    def _run(self, input: InputSchema, _environment: "Environment | None" = None) -> str:  # type: ignore[override]
        # Delegate to environment if available (Phase 3 Docker sandbox)
        if _environment is not None:
            result = _environment.run_command(
                input.command,
                timeout=input.timeout,
            )
            return _truncate(result.combined_output)

        cwd = input.working_dir or os.getcwd()
        result = subprocess.run(
            input.command,
            shell=True,
            capture_output=True,
            text=True,
            cwd=cwd,
            timeout=input.timeout,
        )
        output = ""
        if result.stdout:
            output += result.stdout
        if result.stderr:
            output += "\n[stderr]\n" + result.stderr
        output += f"\n[exit code: {result.returncode}]"
        return _truncate(output.strip())


# ---------------------------------------------------------------------------
# 4. SearchCodeTool
# ---------------------------------------------------------------------------


class SearchCodeTool(BaseTool):
    name = "search_code"
    description = (
        "Search for a regex pattern in source files within a directory. "
        "Returns file paths and matching lines with line numbers."
    )
    permissions = [Permission.READ_FILE]
    timeout_seconds = 30.0

    class InputSchema(BaseModel):
        pattern: str = Field(..., description="Regex pattern to search for.")
        directory: str = Field(default=".", description="Directory to search in.")
        file_pattern: str = Field(
            default="*.py",
            description="Glob pattern to filter files, e.g. '*.py', '*.ts'.",
        )
        max_results: int = Field(default=50, ge=1, le=200)

    def _run(self, input: InputSchema) -> str:  # type: ignore[override]
        root = Path(input.directory)
        if not root.exists():
            raise FileNotFoundError(f"Directory not found: {input.directory}")

        regex = re.compile(input.pattern)
        results: list[str] = []

        for filepath in sorted(root.rglob(input.file_pattern)):
            if ".venv" in filepath.parts or "__pycache__" in filepath.parts:
                continue
            try:
                for i, line in enumerate(
                    filepath.read_text(encoding="utf-8", errors="replace").splitlines(),
                    start=1,
                ):
                    if regex.search(line):
                        results.append(f"{filepath}:{i}: {line.rstrip()}")
                        if len(results) >= input.max_results:
                            break
            except Exception:
                continue
            if len(results) >= input.max_results:
                break

        if not results:
            return f"No matches found for pattern '{input.pattern}'"
        return _truncate("\n".join(results))


# ---------------------------------------------------------------------------
# 5. RunTestsTool
# ---------------------------------------------------------------------------


class RunTestsTool(BaseTool):
    name = "run_tests"
    description = (
        "Run pytest and return the results. "
        "Optionally target a specific test file or directory."
    )
    permissions = [Permission.EXECUTE_COMMAND]
    timeout_seconds = 120.0

    class InputSchema(BaseModel):
        path: str = Field(
            default="tests/",
            description="Test file or directory to run.",
        )
        working_dir: str | None = Field(
            default=None,
            description="Project root to run pytest from.",
        )
        extra_args: str = Field(
            default="-v",
            description="Extra pytest arguments, e.g. '-v -x --tb=short'.",
        )

    def _run(self, input: InputSchema, _environment: "Environment | None" = None) -> str:  # type: ignore[override]
        # Delegate to environment if available (Phase 3 Docker sandbox)
        if _environment is not None:
            cmd = f"python -m pytest {input.path} {input.extra_args}"
            result = _environment.run_command(cmd, timeout=self.timeout_seconds)
            return _truncate(result.combined_output)

        cwd = input.working_dir or os.getcwd()
        cmd = f"python -m pytest {input.path} {input.extra_args}"
        result = subprocess.run(
            cmd,
            shell=True,
            capture_output=True,
            text=True,
            cwd=cwd,
            timeout=self.timeout_seconds,
        )
        output = result.stdout + "\n" + result.stderr
        output += f"\n[exit code: {result.returncode}]"
        return _truncate(output.strip())


# ---------------------------------------------------------------------------
# 6. GitDiffTool
# ---------------------------------------------------------------------------


class GitDiffTool(BaseTool):
    name = "git_diff"
    description = (
        "Show the git diff for the repository. "
        "Returns unstaged changes by default. "
        "Pass staged=True for staged changes."
    )
    permissions = [Permission.GIT]
    timeout_seconds = 15.0

    class InputSchema(BaseModel):
        working_dir: str | None = Field(default=None)
        staged: bool = Field(default=False, description="Show staged diff instead of unstaged.")
        file_path: str | None = Field(default=None, description="Limit diff to a specific file.")

    def _run(self, input: InputSchema) -> str:  # type: ignore[override]
        cwd = input.working_dir or os.getcwd()
        cmd = "git diff"
        if input.staged:
            cmd += " --staged"
        if input.file_path:
            cmd += f" -- {input.file_path}"

        result = subprocess.run(
            cmd, shell=True, capture_output=True, text=True, cwd=cwd, timeout=15
        )
        output = result.stdout or "(no diff)"
        if result.stderr:
            output += "\n[stderr] " + result.stderr
        return _truncate(output)


# ---------------------------------------------------------------------------
# 7. GitStatusTool
# ---------------------------------------------------------------------------


class GitStatusTool(BaseTool):
    name = "git_status"
    description = "Show the current git status of the repository."
    permissions = [Permission.GIT]
    timeout_seconds = 10.0

    class InputSchema(BaseModel):
        working_dir: str | None = Field(default=None)

    def _run(self, input: InputSchema) -> str:  # type: ignore[override]
        cwd = input.working_dir or os.getcwd()
        result = subprocess.run(
            "git status", shell=True, capture_output=True, text=True, cwd=cwd, timeout=10
        )
        return _truncate(result.stdout + result.stderr)
