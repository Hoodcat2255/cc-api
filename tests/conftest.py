"""Common test fixtures for stream-claude test suite."""

from __future__ import annotations

import json
import os
import subprocess
from typing import Any
from unittest.mock import MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# Sample NDJSON events representing a full Claude CLI stream-json session
# ---------------------------------------------------------------------------


@pytest.fixture
def sample_system_event() -> dict[str, Any]:
    """Raw dict for a system initialization event."""
    return {
        "type": "system",
        "session_id": "sess-abc123",
        "model": "claude-sonnet-4-5-20250929",
    }


@pytest.fixture
def sample_text_event() -> dict[str, Any]:
    """Raw dict for an assistant event with text content block."""
    return {
        "type": "assistant",
        "message": {
            "content": [
                {"type": "text", "text": "Hello, world!"}
            ]
        },
    }


@pytest.fixture
def sample_tool_use_event() -> dict[str, Any]:
    """Raw dict for an assistant event with tool_use content block."""
    return {
        "type": "assistant",
        "message": {
            "content": [
                {
                    "type": "tool_use",
                    "name": "Read",
                    "input": {"file_path": "/tmp/test.py"},
                    "id": "tool-001",
                }
            ]
        },
    }


@pytest.fixture
def sample_tool_result_event() -> dict[str, Any]:
    """Raw dict for an assistant event with tool_result content block."""
    return {
        "type": "assistant",
        "message": {
            "content": [
                {
                    "type": "tool_result",
                    "name": "Read",
                    "content": "file contents here",
                    "tool_use_id": "tool-001",
                    "is_error": False,
                }
            ]
        },
    }


@pytest.fixture
def sample_result_event() -> dict[str, Any]:
    """Raw dict for a result event with token usage and cost."""
    return {
        "type": "result",
        "subtype": "success",
        "is_error": False,
        "duration_ms": 4200,
        "num_turns": 1,
        "result": "Hello, world!",
        "total_cost_usd": 0.0123,
        "usage": {
            "input_tokens": 1500,
            "output_tokens": 350,
            "cache_creation_input_tokens": 0,
            "cache_read_input_tokens": 0,
        },
        "modelUsage": {
            "claude-sonnet-4-5-20250929": {
                "inputTokens": 1500,
                "outputTokens": 350,
                "cacheReadInputTokens": 0,
                "cacheCreationInputTokens": 0,
                "costUSD": 0.0123,
            }
        },
    }


@pytest.fixture
def sample_error_event() -> dict[str, Any]:
    """Raw dict for an error event."""
    return {
        "type": "error",
        "error": "Rate limit exceeded",
        "code": "rate_limit",
    }


@pytest.fixture
def sample_ndjson_lines(
    sample_system_event: dict[str, Any],
    sample_text_event: dict[str, Any],
    sample_tool_use_event: dict[str, Any],
    sample_tool_result_event: dict[str, Any],
    sample_result_event: dict[str, Any],
) -> list[str]:
    """List of realistic NDJSON lines representing a full session.

    Includes: system, assistant text, tool_use, tool_result, result events.
    """
    events = [
        sample_system_event,
        sample_text_event,
        sample_tool_use_event,
        sample_tool_result_event,
        sample_result_event,
    ]
    return [json.dumps(e) for e in events]


# ---------------------------------------------------------------------------
# Mock subprocess helpers
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_process():
    """Factory fixture: creates a mock subprocess.Popen with configurable stdout.

    Usage:
        proc = mock_process(lines=[b'{"type":"system"}\\n'], returncode=0)
    """

    def _factory(
        lines: list[bytes] | None = None,
        stderr: bytes = b"",
        returncode: int = 0,
    ) -> MagicMock:
        proc = MagicMock(spec=subprocess.Popen)
        proc.returncode = returncode
        proc.pid = 12345

        # stdout is an iterable of raw lines
        if lines is None:
            lines = []
        proc.stdout = iter(lines)
        proc.stdout.__iter__ = lambda self: iter(lines)

        # stderr.read() returns the stderr bytes
        proc.stderr = MagicMock()
        proc.stderr.read.return_value = stderr

        # poll returns None while "running", then returncode
        # Default: process already finished
        proc.poll.return_value = returncode
        proc.wait.return_value = returncode

        return proc

    return _factory


@pytest.fixture
def mock_cli_path():
    """Patches shutil.which to return a fake claude CLI path."""
    with patch("shutil.which", return_value="/usr/local/bin/claude") as m:
        yield m


@pytest.fixture
def tmp_config_dir(tmp_path):
    """Creates a temp directory structure for ConfigManager tests.

    Returns a dict with paths:
      - global_config: path to the global config.json
      - project_dir: path to a project directory (can place .stream-claude.json in it)
    """
    global_dir = tmp_path / ".config" / "stream-claude"
    global_dir.mkdir(parents=True)
    global_config = global_dir / "config.json"

    project_dir = tmp_path / "my-project"
    project_dir.mkdir()

    return {
        "global_dir": global_dir,
        "global_config": global_config,
        "project_dir": project_dir,
        "root": tmp_path,
    }
