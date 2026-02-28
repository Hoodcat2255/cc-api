"""Tests for OutputFormatter."""

from __future__ import annotations

import io
import json
import time

import pytest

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
from stream_claude.formatter import OutputFormatter


class TestTextFormatHappyPath:
    """OutputFormatter text format happy path tests."""

    def test_text_event_writes_text_without_newline(self):
        output = io.StringIO()
        fmt = OutputFormatter(format="text", output=output, color=False)
        event = TextEvent(type="text", text="Hello")
        fmt.handle(event)
        assert output.getvalue() == "Hello"

    def test_tool_use_event_writes_tool_marker(self):
        output = io.StringIO()
        fmt = OutputFormatter(format="text", output=output, color=False)
        event = ToolUseEvent(type="tool_use", tool_name="Read", tool_input={})
        fmt.handle(event)
        assert "[Tool: Read]" in output.getvalue()

    def test_error_event_writes_error_message(self):
        output = io.StringIO()
        fmt = OutputFormatter(format="text", output=output, color=False)
        event = ErrorEvent(type="error", message="Something went wrong")
        fmt.handle(event)
        assert "Something went wrong" in output.getvalue()

    def test_done_event_writes_newline(self):
        output = io.StringIO()
        fmt = OutputFormatter(format="text", output=output, color=False)
        event = DoneEvent(type="done")
        fmt.handle(event)
        assert output.getvalue() == "\n"


class TestEventsFormatHappyPath:
    """OutputFormatter events format happy path tests."""

    def test_each_event_as_json_line(self):
        output = io.StringIO()
        fmt = OutputFormatter(format="events", output=output)

        events = [
            SystemEvent(type="system", model="sonnet", session_id="s1"),
            TextEvent(type="text", text="Hi"),
            ToolUseEvent(type="tool_use", tool_name="Read", tool_input={}),
            DoneEvent(type="done", tokens={"input": 100, "output": 50}, cost_usd=0.01),
        ]

        for event in events:
            fmt.handle(event)

        lines = output.getvalue().strip().split("\n")
        assert len(lines) == 4

        # Parse each line as JSON
        parsed = [json.loads(line) for line in lines]
        assert parsed[0]["type"] == "start"
        assert parsed[1]["type"] == "text"
        assert parsed[2]["type"] == "tool_use"
        assert parsed[3]["type"] == "done"


class TestJsonFormatHappyPath:
    """OutputFormatter json format happy path tests."""

    def test_accumulates_and_outputs_on_done(self):
        output = io.StringIO()
        fmt = OutputFormatter(format="json", output=output)

        fmt.handle(SystemEvent(type="system", model="sonnet"))
        fmt.handle(TextEvent(type="text", text="Hello"))
        fmt.handle(TextEvent(type="text", text=" world"))
        fmt.handle(ToolUseEvent(type="tool_use", tool_name="Read", tool_input={}))
        fmt.handle(DoneEvent(
            type="done",
            tokens={"input": 100, "output": 50},
            cost_usd=0.01,
            duration_seconds=2.5,
        ))

        result = json.loads(output.getvalue())
        assert result["text"] == "Hello world"
        assert result["model"] == "sonnet"
        assert result["tokens"] == {"input": 100, "output": 50}
        assert result["cost_usd"] == 0.01
        assert result["tools_used"] == ["Read"]


class TestTextFormatEdgeCases:
    """OutputFormatter text format edge case tests."""

    def test_show_tools_false_skips_tool_use(self):
        output = io.StringIO()
        fmt = OutputFormatter(format="text", output=output, show_tools=False)
        event = ToolUseEvent(type="tool_use", tool_name="Read", tool_input={})
        fmt.handle(event)
        assert output.getvalue() == ""

    def test_color_false_no_ansi_codes(self):
        output = io.StringIO()
        fmt = OutputFormatter(format="text", output=output, color=False)
        event = ToolUseEvent(type="tool_use", tool_name="Read", tool_input={})
        fmt.handle(event)
        assert "\033[" not in output.getvalue()
        assert "[Tool: Read]" in output.getvalue()

    def test_color_true_has_ansi_codes(self):
        output = io.StringIO()
        fmt = OutputFormatter(format="text", output=output, color=True)
        event = ToolUseEvent(type="tool_use", tool_name="Read", tool_input={})
        fmt.handle(event)
        assert "\033[2m" in output.getvalue()
        assert "\033[0m" in output.getvalue()


class TestJsonFormatEdgeCases:
    """OutputFormatter json format edge case tests."""

    def test_handles_missing_cost_usd(self):
        output = io.StringIO()
        fmt = OutputFormatter(format="json", output=output)
        fmt.handle(DoneEvent(type="done", cost_usd=None))
        result = json.loads(output.getvalue())
        assert result["cost_usd"] is None


class TestFinalize:
    """OutputFormatter.finalize tests."""

    def test_returns_stream_result_with_accumulated_data(self):
        """finalize() returns data accumulated via _handle_json path."""
        output = io.StringIO()
        fmt = OutputFormatter(format="json", output=output)

        fmt.handle(TextEvent(type="text", text="Hello"))
        fmt.handle(ToolUseEvent(type="tool_use", tool_name="Read", tool_input={}))
        fmt.handle(DoneEvent(
            type="done",
            tokens={"input": 100, "output": 50},
            cost_usd=0.01,
        ))

        result = fmt.finalize()
        assert isinstance(result, StreamResult)
        assert result.text == "Hello"
        assert result.tools_used == ["Read"]


class TestEventToDict:
    """OutputFormatter._event_to_dict tests."""

    def test_text_event(self):
        fmt = OutputFormatter(format="events")
        d = fmt._event_to_dict(TextEvent(type="text", text="Hi"))
        assert d == {"type": "text", "content": "Hi"}

    def test_tool_use_event(self):
        fmt = OutputFormatter(format="events")
        d = fmt._event_to_dict(ToolUseEvent(
            type="tool_use", tool_name="Read", tool_input={"path": "/tmp"}
        ))
        assert d == {"type": "tool_use", "tool": "Read", "input": {"path": "/tmp"}}

    def test_tool_result_event(self):
        fmt = OutputFormatter(format="events")
        d = fmt._event_to_dict(ToolResultEvent(
            type="tool_result", tool_name="Read", output="data"
        ))
        assert d["type"] == "tool_result"
        assert d["tool"] == "Read"

    def test_error_event(self):
        fmt = OutputFormatter(format="events")
        d = fmt._event_to_dict(ErrorEvent(
            type="error", message="bad", code="500"
        ))
        assert d == {"type": "error", "message": "bad", "code": "500"}

    def test_system_event(self):
        fmt = OutputFormatter(format="events")
        d = fmt._event_to_dict(SystemEvent(
            type="system", model="sonnet", session_id="s1"
        ))
        assert d == {"type": "start", "model": "sonnet", "session_id": "s1"}

    def test_done_event(self):
        fmt = OutputFormatter(format="events")
        d = fmt._event_to_dict(DoneEvent(
            type="done",
            tokens={"input": 100, "output": 50},
            cost_usd=0.01,
            duration_seconds=2.5,
        ))
        assert d["type"] == "done"
        assert d["tokens"] == {"input": 100, "output": 50}
        assert d["cost_usd"] == 0.01

    def test_generic_stream_event(self):
        fmt = OutputFormatter(format="events")
        d = fmt._event_to_dict(StreamEvent(type="unknown"))
        assert d == {"type": "unknown"}
