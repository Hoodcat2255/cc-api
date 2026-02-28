"""Integration tests with mocked subprocess (no real claude CLI)."""

from __future__ import annotations

import io
import json
import subprocess
import time
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from stream_claude.client import StreamCLI
from stream_claude.errors import AuthenticationError, ProcessError
from stream_claude.events import (
    DoneEvent,
    ErrorEvent,
    StreamEvent,
    SystemEvent,
    TextEvent,
    ToolResultEvent,
    ToolUseEvent,
)
from stream_claude.formatter import OutputFormatter
from stream_claude.parser import NDJSONParser
from stream_claude.router import EventRouter


def _ndjson_bytes(events: list[dict[str, Any]]) -> list[bytes]:
    """Convert event dicts to NDJSON byte lines."""
    return [json.dumps(e).encode() + b"\n" for e in events]


def _make_mock_proc(
    lines: list[bytes],
    returncode: int = 0,
    stderr: bytes = b"",
):
    """Create a mock subprocess.Popen without spec to avoid InvalidSpecError."""
    proc = MagicMock()
    proc.returncode = returncode
    proc.pid = 99999
    proc.stdout = iter(lines)
    proc.stderr = MagicMock()
    proc.stderr.read.return_value = stderr
    proc.poll.return_value = returncode
    proc.wait.return_value = returncode
    return proc


class TestFullPipeline:
    """Full pipeline integration: process -> parser -> router -> formatter -> output."""

    def test_full_session_flow(self):
        """Simulate a full session with system, text, tool_use, tool_result, result events."""
        raw_events = [
            {"type": "system", "session_id": "s1", "model": "claude-sonnet-4-5-20250929"},
            {
                "type": "assistant",
                "message": {"content": [{"type": "text", "text": "Let me read that file."}]},
            },
            {
                "type": "assistant",
                "message": {
                    "content": [
                        {
                            "type": "tool_use",
                            "name": "Read",
                            "input": {"file_path": "/tmp/test.py"},
                            "id": "t1",
                        }
                    ]
                },
            },
            {
                "type": "assistant",
                "message": {
                    "content": [
                        {
                            "type": "tool_result",
                            "name": "Read",
                            "content": "print('hello')",
                            "tool_use_id": "t1",
                        }
                    ]
                },
            },
            {
                "type": "assistant",
                "message": {"content": [{"type": "text", "text": " Here is the file content."}]},
            },
            {
                "type": "result",
                "total_cost_usd": 0.0123,
                "usage": {
                    "input_tokens": 1500,
                    "output_tokens": 350,
                    "cache_creation_input_tokens": 0,
                    "cache_read_input_tokens": 0,
                },
                "duration_ms": 4200,
                "num_turns": 1,
            },
        ]

        # Simulate parser -> router -> formatter pipeline
        parser = NDJSONParser()
        router = EventRouter()
        output = io.StringIO()
        formatter = OutputFormatter(format="events", output=output)

        ndjson_text = "\n".join(json.dumps(e) for e in raw_events) + "\n"
        parsed_objects = parser.feed(ndjson_text)
        assert len(parsed_objects) == 6

        events_collected = []
        for obj in parsed_objects:
            event = router.route(obj)
            if event is not None:
                events_collected.append(event)
                formatter.handle(event)

        # Verify event types
        assert isinstance(events_collected[0], SystemEvent)
        assert isinstance(events_collected[1], TextEvent)
        assert isinstance(events_collected[2], ToolUseEvent)
        assert isinstance(events_collected[3], ToolResultEvent)
        assert isinstance(events_collected[4], TextEvent)
        assert isinstance(events_collected[5], DoneEvent)

        # Verify accumulated text
        assert router.accumulated_text == "Let me read that file. Here is the file content."
        assert router.tools_seen == ["Read"]

        # Verify formatter output
        output_lines = output.getvalue().strip().split("\n")
        assert len(output_lines) == 6


class TestErrorScenarios:
    """Error scenario integration tests."""

    @patch("shutil.which", return_value="/usr/local/bin/claude")
    @patch("subprocess.Popen")
    def test_process_exit_code_1_raises_process_error(self, mock_popen_cls, mock_which):
        mock_proc = _make_mock_proc([], returncode=1, stderr=b"Something went wrong")
        mock_popen_cls.return_value = mock_proc

        cli = StreamCLI(retry=False)
        with pytest.raises(ProcessError) as exc_info:
            list(cli.stream("Hello"))
        assert exc_info.value.exit_code == 1

    @patch("shutil.which", return_value="/usr/local/bin/claude")
    @patch("subprocess.Popen")
    def test_auth_in_stderr_raises_authentication_error(self, mock_popen_cls, mock_which):
        mock_proc = _make_mock_proc(
            [], returncode=1, stderr=b"Error: authentication failed"
        )
        mock_popen_cls.return_value = mock_proc

        cli = StreamCLI(retry=False)
        with pytest.raises(AuthenticationError):
            list(cli.stream("Hello"))


class TestMultiTurnConversation:
    """Multi-turn conversation with tool use events."""

    def test_multiple_tool_uses(self):
        """Simulate a conversation with multiple tool uses."""
        raw_events = [
            {"type": "system", "session_id": "s1", "model": "sonnet"},
            {
                "type": "assistant",
                "message": {"content": [{"type": "text", "text": "Checking..."}]},
            },
            {
                "type": "assistant",
                "message": {
                    "content": [
                        {"type": "tool_use", "name": "Read", "input": {}, "id": "t1"}
                    ]
                },
            },
            {
                "type": "assistant",
                "message": {
                    "content": [
                        {
                            "type": "tool_result",
                            "name": "Read",
                            "content": "file data",
                            "tool_use_id": "t1",
                        }
                    ]
                },
            },
            {
                "type": "assistant",
                "message": {
                    "content": [
                        {"type": "tool_use", "name": "Write", "input": {}, "id": "t2"}
                    ]
                },
            },
            {
                "type": "assistant",
                "message": {"content": [{"type": "text", "text": " Done!"}]},
            },
            {
                "type": "result",
                "total_cost_usd": 0.025,
                "usage": {
                    "input_tokens": 2000,
                    "output_tokens": 500,
                    "cache_creation_input_tokens": 0,
                    "cache_read_input_tokens": 0,
                },
                "duration_ms": 6000,
                "num_turns": 2,
            },
        ]

        parser = NDJSONParser()
        router = EventRouter()

        ndjson_text = "\n".join(json.dumps(e) for e in raw_events) + "\n"
        parsed_objects = parser.feed(ndjson_text)

        events_collected = []
        for obj in parsed_objects:
            event = router.route(obj)
            if event is not None:
                events_collected.append(event)

        # Verify tools tracked
        assert router.tools_seen == ["Read", "Write"]
        assert router.accumulated_text == "Checking... Done!"

        # Verify done event
        done_events = [e for e in events_collected if isinstance(e, DoneEvent)]
        assert len(done_events) == 1
        assert done_events[0].cost_usd == 0.025
        assert done_events[0].num_turns == 2


class TestCostTrackingThroughStream:
    """Cost tracking through a full stream."""

    @patch("shutil.which", return_value="/usr/local/bin/claude")
    @patch("subprocess.Popen")
    def test_cost_tracked_from_done_event(self, mock_popen_cls, mock_which):
        events = [
            {"type": "system", "session_id": "s1", "model": "sonnet"},
            {
                "type": "assistant",
                "message": {"content": [{"type": "text", "text": "Hi"}]},
            },
            {
                "type": "result",
                "total_cost_usd": 0.006,
                "usage": {
                    "input_tokens": 1000,
                    "output_tokens": 200,
                    "cache_creation_input_tokens": 0,
                    "cache_read_input_tokens": 0,
                },
                "duration_ms": 2000,
                "num_turns": 1,
            },
        ]
        mock_proc = _make_mock_proc(_ndjson_bytes(events))
        mock_popen_cls.return_value = mock_proc

        cli = StreamCLI(retry=False)
        collected = list(cli.stream("Hello"))

        # Check cost tracker was updated
        session = cli.cost_tracker.session
        assert len(session.records) == 1
        assert session.records[0].cost_usd == 0.006
        assert session.total_input_tokens == 1000
        assert session.total_output_tokens == 200
