"""Tests for stream event dataclasses."""

from __future__ import annotations

import time
from unittest.mock import patch

from stream_claude.events import (
    DoneEvent,
    ErrorEvent,
    StreamEvent,
    StreamResult,
    SystemEvent,
    TextEvent,
    ToolResultEvent,
    ToolUseEvent,
)


class TestStreamEvent:
    """StreamEvent base class tests."""

    def test_instantiation_with_defaults(self):
        event = StreamEvent(type="test")
        assert event.type == "test"
        assert isinstance(event.timestamp, float)
        assert event.raw == {}

    def test_instantiation_with_explicit_values(self):
        raw = {"foo": "bar"}
        event = StreamEvent(type="custom", timestamp=1234.5, raw=raw)
        assert event.type == "custom"
        assert event.timestamp == 1234.5
        assert event.raw == raw

    def test_timestamp_auto_generated(self):
        before = time.time()
        event = StreamEvent(type="test")
        after = time.time()
        assert before <= event.timestamp <= after


class TestSystemEvent:
    """SystemEvent tests."""

    def test_defaults(self):
        event = SystemEvent(type="system")
        assert event.session_id == ""
        assert event.model == ""

    def test_explicit_values(self):
        event = SystemEvent(
            type="system",
            session_id="sess-123",
            model="claude-sonnet-4-5-20250929",
        )
        assert event.session_id == "sess-123"
        assert event.model == "claude-sonnet-4-5-20250929"


class TestTextEvent:
    """TextEvent tests."""

    def test_defaults(self):
        event = TextEvent(type="text")
        assert event.text == ""
        assert event.snapshot == ""

    def test_snapshot_field(self):
        event = TextEvent(type="text", text="Hello", snapshot="Hello world")
        assert event.text == "Hello"
        assert event.snapshot == "Hello world"


class TestToolUseEvent:
    """ToolUseEvent tests."""

    def test_defaults(self):
        event = ToolUseEvent(type="tool_use")
        assert event.tool_name == ""
        assert event.tool_input == {}
        assert event.tool_use_id == ""

    def test_explicit_values(self):
        event = ToolUseEvent(
            type="tool_use",
            tool_name="Read",
            tool_input={"file_path": "/tmp/test.py"},
            tool_use_id="tool-001",
        )
        assert event.tool_name == "Read"
        assert event.tool_input == {"file_path": "/tmp/test.py"}
        assert event.tool_use_id == "tool-001"


class TestToolResultEvent:
    """ToolResultEvent tests."""

    def test_defaults(self):
        event = ToolResultEvent(type="tool_result")
        assert event.tool_name == ""
        assert event.output == ""
        assert event.tool_use_id == ""
        assert event.is_error is False

    def test_explicit_values(self):
        event = ToolResultEvent(
            type="tool_result",
            tool_name="Read",
            output="file contents",
            tool_use_id="tool-001",
            is_error=True,
        )
        assert event.output == "file contents"
        assert event.is_error is True


class TestErrorEvent:
    """ErrorEvent tests."""

    def test_defaults(self):
        event = ErrorEvent(type="error")
        assert event.message == ""
        assert event.code is None

    def test_explicit_values(self):
        event = ErrorEvent(type="error", message="Something failed", code="500")
        assert event.message == "Something failed"
        assert event.code == "500"


class TestDoneEvent:
    """DoneEvent tests."""

    def test_defaults(self):
        event = DoneEvent(type="done")
        assert event.text == ""
        assert event.tokens == {}
        assert event.cost_usd is None
        assert event.duration_seconds == 0.0
        assert event.num_turns == 0

    def test_with_token_and_cost_data(self):
        event = DoneEvent(
            type="done",
            text="Hello, world!",
            tokens={"input": 1000, "output": 200},
            cost_usd=0.0123,
            duration_seconds=4.2,
            num_turns=1,
        )
        assert event.text == "Hello, world!"
        assert event.tokens["input"] == 1000
        assert event.tokens["output"] == 200
        assert event.cost_usd == 0.0123
        assert event.duration_seconds == 4.2
        assert event.num_turns == 1


class TestStreamResult:
    """StreamResult tests."""

    def test_defaults(self):
        result = StreamResult()
        assert result.text == ""
        assert result.tokens == {}
        assert result.cost_usd is None
        assert result.tools_used == []
        assert result.duration_seconds == 0.0
        assert result.exit_code == 0
        assert result.num_turns == 0

    def test_explicit_values(self):
        result = StreamResult(
            text="Hello",
            tokens={"input": 500, "output": 100},
            cost_usd=0.005,
            tools_used=["Read", "Write"],
            duration_seconds=2.5,
            exit_code=0,
            num_turns=2,
        )
        assert result.text == "Hello"
        assert result.tokens == {"input": 500, "output": 100}
        assert result.cost_usd == 0.005
        assert result.tools_used == ["Read", "Write"]
        assert result.duration_seconds == 2.5
        assert result.num_turns == 2


class TestStreamResultSessionId:
    """StreamResult session_id field tests (TDD RED)."""

    def test_stream_result_has_session_id_field(self):
        """StreamResult() should have a session_id attribute defaulting to empty string."""
        result = StreamResult()
        assert hasattr(result, "session_id")
        assert result.session_id == ""

    def test_stream_result_session_id_can_be_set(self):
        """StreamResult(session_id='sess-123') should store the value."""
        result = StreamResult(session_id="sess-123")
        assert result.session_id == "sess-123"
