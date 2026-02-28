"""Tests for EventRouter."""

from __future__ import annotations

from typing import Any

from stream_claude.events import (
    DoneEvent,
    ErrorEvent,
    StreamEvent,
    SystemEvent,
    TextEvent,
    ToolResultEvent,
    ToolUseEvent,
)
from stream_claude.router import EventRouter


class TestRouteHappyPath:
    """EventRouter happy path tests."""

    def test_route_system_event(self, sample_system_event: dict[str, Any]):
        router = EventRouter()
        event = router.route(sample_system_event)
        assert isinstance(event, SystemEvent)
        assert event.session_id == "sess-abc123"
        assert event.model == "claude-sonnet-4-5-20250929"

    def test_route_assistant_text_event(self, sample_text_event: dict[str, Any]):
        router = EventRouter()
        event = router.route(sample_text_event)
        assert isinstance(event, TextEvent)
        assert event.text == "Hello, world!"
        assert event.snapshot == "Hello, world!"

    def test_route_assistant_tool_use_event(self, sample_tool_use_event: dict[str, Any]):
        router = EventRouter()
        event = router.route(sample_tool_use_event)
        assert isinstance(event, ToolUseEvent)
        assert event.tool_name == "Read"
        assert event.tool_input == {"file_path": "/tmp/test.py"}
        assert event.tool_use_id == "tool-001"

    def test_route_assistant_tool_result_event(self, sample_tool_result_event: dict[str, Any]):
        router = EventRouter()
        event = router.route(sample_tool_result_event)
        assert isinstance(event, ToolResultEvent)
        assert event.output == "file contents here"
        assert event.is_error is False

    def test_route_result_event(self, sample_result_event: dict[str, Any]):
        router = EventRouter()
        event = router.route(sample_result_event)
        assert isinstance(event, DoneEvent)
        assert event.tokens == {"input": 1500, "output": 350, "cache_creation": 0, "cache_read": 0}
        assert event.cost_usd == 0.0123
        assert event.duration_seconds == 4.2
        assert event.num_turns == 1
        assert event.model_usage == sample_result_event["modelUsage"]

    def test_route_error_event(self, sample_error_event: dict[str, Any]):
        router = EventRouter()
        event = router.route(sample_error_event)
        assert isinstance(event, ErrorEvent)
        assert event.message == "Rate limit exceeded"
        assert event.code == "rate_limit"

    def test_accumulated_text_across_multiple_events(self):
        router = EventRouter()
        event1_raw = {
            "type": "assistant",
            "message": {"content": [{"type": "text", "text": "Hello"}]},
        }
        event2_raw = {
            "type": "assistant",
            "message": {"content": [{"type": "text", "text": ", world!"}]},
        }
        e1 = router.route(event1_raw)
        e2 = router.route(event2_raw)
        assert isinstance(e1, TextEvent)
        assert isinstance(e2, TextEvent)
        assert e1.snapshot == "Hello"
        assert e2.snapshot == "Hello, world!"
        assert router.accumulated_text == "Hello, world!"

    def test_tools_seen_tracks_unique_tools(self):
        router = EventRouter()
        tool1 = {
            "type": "assistant",
            "message": {
                "content": [
                    {"type": "tool_use", "name": "Read", "input": {}, "id": "t1"}
                ]
            },
        }
        tool2 = {
            "type": "assistant",
            "message": {
                "content": [
                    {"type": "tool_use", "name": "Write", "input": {}, "id": "t2"}
                ]
            },
        }
        tool3 = {
            "type": "assistant",
            "message": {
                "content": [
                    {"type": "tool_use", "name": "Read", "input": {}, "id": "t3"}
                ]
            },
        }
        router.route(tool1)
        router.route(tool2)
        router.route(tool3)
        assert router.tools_seen == ["Read", "Write"]

    def test_reset_clears_state(self):
        router = EventRouter()
        text_raw = {
            "type": "assistant",
            "message": {"content": [{"type": "text", "text": "Hi"}]},
        }
        tool_raw = {
            "type": "assistant",
            "message": {
                "content": [
                    {"type": "tool_use", "name": "Read", "input": {}, "id": "t1"}
                ]
            },
        }
        router.route(text_raw)
        router.route(tool_raw)
        assert router.accumulated_text == "Hi"
        assert len(router.tools_seen) == 1

        router.reset()
        assert router.accumulated_text == ""
        assert router.tools_seen == []


class TestRouteEdgeCases:
    """EventRouter edge case tests."""

    def test_unknown_event_type_returns_generic_stream_event(self):
        router = EventRouter()
        raw = {"type": "unknown_type", "data": "something"}
        event = router.route(raw)
        assert isinstance(event, StreamEvent)
        assert not isinstance(event, (SystemEvent, TextEvent, ToolUseEvent, DoneEvent, ErrorEvent))
        assert event.type == "unknown_type"
        assert event.raw == raw

    def test_assistant_with_string_content(self):
        router = EventRouter()
        raw = {
            "type": "assistant",
            "message": {"content": "Simple string content"},
        }
        event = router.route(raw)
        assert isinstance(event, TextEvent)
        assert event.text == "Simple string content"

    def test_assistant_with_empty_content_list(self):
        router = EventRouter()
        raw = {"type": "assistant", "message": {"content": []}}
        event = router.route(raw)
        assert event is None

    def test_tool_result_with_list_content(self):
        router = EventRouter()
        raw = {
            "type": "assistant",
            "message": {
                "content": [
                    {
                        "type": "tool_result",
                        "name": "Read",
                        "content": [
                            {"text": "line 1"},
                            {"text": "line 2"},
                        ],
                        "tool_use_id": "t1",
                    }
                ]
            },
        }
        event = router.route(raw)
        assert isinstance(event, ToolResultEvent)
        assert event.output == "line 1\nline 2"

    def test_result_event_with_missing_optional_fields(self):
        router = EventRouter()
        raw = {"type": "result"}
        event = router.route(raw)
        assert isinstance(event, DoneEvent)
        assert event.cost_usd is None
        assert event.tokens == {"input": 0, "output": 0, "cache_creation": 0, "cache_read": 0}
        assert event.duration_seconds == 0.0
        assert event.num_turns == 0
        assert event.model_usage == {}

    def test_route_with_empty_dict(self):
        router = EventRouter()
        event = router.route({})
        # Empty dict has type="" which is unknown
        assert isinstance(event, StreamEvent)
        assert event.type == ""
