"""
tests/test_tools.py
-------------------
Unit tests for core tools and the ToolExecutor.
No LLM calls, no network — all local filesystem/process operations.
"""

import os
import pytest
from pathlib import Path

from nexora.tools.implementations import (
    ReadFileTool,
    WriteFileTool,
    RunCommandTool,
    SearchCodeTool,
    GitStatusTool,
)
from nexora.tools.registry import ToolRegistry
from nexora.tools.executor import ToolExecutor


# ---------------------------------------------------------------------------
# ReadFileTool
# ---------------------------------------------------------------------------


def test_read_file_success(tmp_path: Path):
    f = tmp_path / "hello.txt"
    f.write_text("line one\nline two\nline three")
    tool = ReadFileTool()
    event = tool.execute(path=str(f))
    assert event.success
    assert "line one" in event.output
    assert "1: line one" in event.output  # numbered lines


def test_read_file_specific_lines(tmp_path: Path):
    f = tmp_path / "sample.txt"
    f.write_text("a\nb\nc\nd\ne")
    tool = ReadFileTool()
    event = tool.execute(path=str(f), start_line=2, end_line=4)
    assert event.success
    assert "2: b" in event.output
    assert "4: d" in event.output
    assert "1: a" not in event.output


def test_read_file_missing():
    tool = ReadFileTool()
    event = tool.execute(path="/nonexistent/path/file.txt")
    assert not event.success
    assert event.error is not None
    assert "not found" in event.error.lower()


# ---------------------------------------------------------------------------
# WriteFileTool
# ---------------------------------------------------------------------------


def test_write_file_creates_file(tmp_path: Path):
    target = tmp_path / "output.txt"
    tool = WriteFileTool()
    event = tool.execute(path=str(target), content="hello nexora")
    assert event.success
    assert target.read_text() == "hello nexora"


def test_write_file_creates_parent_dirs(tmp_path: Path):
    target = tmp_path / "deep" / "nested" / "file.txt"
    tool = WriteFileTool()
    event = tool.execute(path=str(target), content="deep write")
    assert event.success
    assert target.read_text() == "deep write"


def test_write_file_overwrites(tmp_path: Path):
    target = tmp_path / "file.txt"
    target.write_text("old content")
    tool = WriteFileTool()
    tool.execute(path=str(target), content="new content")
    assert target.read_text() == "new content"


# ---------------------------------------------------------------------------
# RunCommandTool
# ---------------------------------------------------------------------------


def test_run_command_echo():
    tool = RunCommandTool()
    event = tool.execute(command="echo hello")
    assert event.success
    assert "hello" in event.output


def test_run_command_captures_exit_code():
    tool = RunCommandTool()
    event = tool.execute(command="exit 1", timeout=5.0)
    assert "[exit code: 1]" in event.output


def test_run_command_with_working_dir(tmp_path: Path):
    tool = RunCommandTool()
    event = tool.execute(command="pwd", working_dir=str(tmp_path))
    assert event.success
    assert str(tmp_path) in event.output


# ---------------------------------------------------------------------------
# SearchCodeTool
# ---------------------------------------------------------------------------


def test_search_code_finds_pattern(tmp_path: Path):
    (tmp_path / "a.py").write_text("def hello():\n    pass\n")
    (tmp_path / "b.py").write_text("def world():\n    pass\n")
    tool = SearchCodeTool()
    event = tool.execute(pattern="def hello", directory=str(tmp_path))
    assert event.success
    assert "a.py" in event.output
    assert "b.py" not in event.output


def test_search_code_no_match(tmp_path: Path):
    (tmp_path / "a.py").write_text("x = 1\n")
    tool = SearchCodeTool()
    event = tool.execute(pattern="nonexistent_pattern_xyz", directory=str(tmp_path))
    assert event.success
    assert "No matches" in event.output


# ---------------------------------------------------------------------------
# ToolRegistry
# ---------------------------------------------------------------------------


def test_registry_default_has_all_tools():
    registry = ToolRegistry.default()
    expected = {"read_file", "write_file", "run_command", "search_code",
                "run_tests", "git_diff", "git_status"}
    assert expected == set(registry.names())


def test_registry_get_unknown_raises():
    registry = ToolRegistry.default()
    with pytest.raises(KeyError, match="not registered"):
        registry.get("nonexistent_tool")


def test_registry_openai_schemas_format():
    registry = ToolRegistry.default()
    schemas = registry.openai_schemas()
    assert len(schemas) == 7
    for schema in schemas:
        assert schema["type"] == "function"
        assert "name" in schema["function"]
        assert "description" in schema["function"]
        assert "parameters" in schema["function"]


# ---------------------------------------------------------------------------
# ToolExecutor
# ---------------------------------------------------------------------------


def test_executor_runs_known_tool():
    registry = ToolRegistry.default()
    executor = ToolExecutor(registry)
    event = executor.run("run_command", {"command": "echo nexora"})
    assert event.success
    assert "nexora" in event.output


def test_executor_unknown_tool_returns_error_event():
    registry = ToolRegistry.default()
    executor = ToolExecutor(registry)
    event = executor.run("nonexistent_tool", {})
    assert not event.success
    assert event.error is not None


def test_executor_bad_json_args():
    registry = ToolRegistry.default()
    executor = ToolExecutor(registry)
    event = executor.run_from_llm_call("run_command", "NOT VALID JSON {{{")
    assert not event.success
    assert "Invalid JSON" in event.error


def test_executor_valid_json_args():
    registry = ToolRegistry.default()
    executor = ToolExecutor(registry)
    import json
    event = executor.run_from_llm_call("run_command", json.dumps({"command": "echo test"}))
    assert event.success
    assert "test" in event.output
