"""EventRouter: Route raw NDJSON events to typed StreamEvent objects."""

from __future__ import annotations

import logging
import time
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

logger = logging.getLogger(__name__)


class EventRouter:
    """Route raw JSON dicts from stream-json to typed StreamEvent objects.

    Maintains accumulated text state for TextEvent.snapshot.
    """

    def __init__(self) -> None:
        self._accumulated_text: str = ""
        self._start_time: float = time.monotonic()
        self._tools_seen: list[str] = []

    def route(self, raw: dict[str, Any]) -> StreamEvent | None:
        """Convert a raw JSON dict to a typed StreamEvent.

        Args:
            raw: Parsed JSON dict from NDJSON stream.

        Returns:
            Typed StreamEvent, or None if the event should be skipped.
        """
        event_type = raw.get("type", "")
        now = time.time()

        if event_type == "system":
            return self._route_system(raw, now)
        elif event_type == "assistant":
            return self._route_assistant(raw, now)
        elif event_type == "result":
            return self._route_result(raw, now)
        elif event_type == "error":
            return self._route_error(raw, now)
        else:
            logger.debug("Unknown event type: %s", event_type)
            return StreamEvent(type=event_type, timestamp=now, raw=raw)

    def _route_system(self, raw: dict[str, Any], ts: float) -> SystemEvent:
        """Route system initialization events."""
        return SystemEvent(
            type="system",
            timestamp=ts,
            raw=raw,
            session_id=raw.get("session_id", ""),
            model=raw.get("model", ""),
        )

    def _route_assistant(
        self, raw: dict[str, Any], ts: float
    ) -> StreamEvent | None:
        """Route assistant message events.

        Assistant events contain a 'message' field with content blocks.
        Content blocks can be text or tool_use.
        """
        message = raw.get("message", {})
        content = message.get("content", [])

        if isinstance(content, str):
            # Simple string content
            self._accumulated_text += content
            return TextEvent(
                type="text",
                timestamp=ts,
                raw=raw,
                text=content,
                snapshot=self._accumulated_text,
            )

        if not isinstance(content, list):
            return None

        # Process content blocks - return the first meaningful event
        # In practice, each assistant message typically has one content block
        for block in content:
            if not isinstance(block, dict):
                continue

            block_type = block.get("type", "")

            if block_type == "text":
                text = block.get("text", "")
                if text:
                    self._accumulated_text += text
                    return TextEvent(
                        type="text",
                        timestamp=ts,
                        raw=raw,
                        text=text,
                        snapshot=self._accumulated_text,
                    )

            elif block_type == "tool_use":
                tool_name = block.get("name", "unknown")
                if tool_name not in self._tools_seen:
                    self._tools_seen.append(tool_name)
                return ToolUseEvent(
                    type="tool_use",
                    timestamp=ts,
                    raw=raw,
                    tool_name=tool_name,
                    tool_input=block.get("input", {}),
                    tool_use_id=block.get("id", ""),
                )

            elif block_type == "tool_result":
                tool_name = block.get("name", "unknown")
                output = block.get("content", "")
                if isinstance(output, list):
                    # tool_result content can be a list of text blocks
                    output = "\n".join(
                        b.get("text", "") for b in output if isinstance(b, dict)
                    )
                return ToolResultEvent(
                    type="tool_result",
                    timestamp=ts,
                    raw=raw,
                    tool_name=tool_name,
                    output=str(output),
                    tool_use_id=block.get("tool_use_id", ""),
                    is_error=block.get("is_error", False),
                )

        return None

    def _route_result(self, raw: dict[str, Any], ts: float) -> DoneEvent:
        """Route result/completion events."""
        duration_ms = raw.get("duration_ms", 0)
        usage = raw.get("usage", {})
        return DoneEvent(
            type="done",
            timestamp=ts,
            raw=raw,
            text=self._accumulated_text,
            tokens={
                "input": usage.get("input_tokens", 0),
                "output": usage.get("output_tokens", 0),
                "cache_creation": usage.get("cache_creation_input_tokens", 0),
                "cache_read": usage.get("cache_read_input_tokens", 0),
            },
            cost_usd=raw.get("total_cost_usd"),
            duration_seconds=duration_ms / 1000 if duration_ms else 0.0,
            num_turns=raw.get("num_turns", 0),
            model_usage=raw.get("modelUsage", {}),
        )

    def _route_error(self, raw: dict[str, Any], ts: float) -> ErrorEvent:
        """Route error events."""
        return ErrorEvent(
            type="error",
            timestamp=ts,
            raw=raw,
            message=raw.get("error", raw.get("message", "Unknown error")),
            code=raw.get("code"),
        )

    @property
    def accumulated_text(self) -> str:
        """Get the accumulated text so far."""
        return self._accumulated_text

    @property
    def tools_seen(self) -> list[str]:
        """Get list of tools used so far."""
        return list(self._tools_seen)

    def reset(self) -> None:
        """Reset accumulated state."""
        self._accumulated_text = ""
        self._start_time = time.monotonic()
        self._tools_seen.clear()
