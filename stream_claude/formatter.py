"""Output formatting for stream events."""

from __future__ import annotations

import json
import sys
import time
from typing import IO, Any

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


class OutputFormatter:
    """Format stream events for output.

    Supports three output modes:
    - text: Print only text content (default)
    - events: Print each event as a JSON line
    - json: Accumulate all events and print final JSON

    Args:
        format: Output format ("text", "events", "json").
        output: Output stream (default: sys.stdout).
        color: Whether to use ANSI colors (default: True).
        show_tools: Whether to show tool use events in text mode (default: True).
    """

    def __init__(
        self,
        *,
        format: str = "text",
        output: IO[str] | None = None,
        color: bool = True,
        show_tools: bool = True,
    ) -> None:
        self.format = format
        self.output = output or sys.stdout
        self.color = color
        self.show_tools = show_tools

        # Accumulator for json format
        self._text_parts: list[str] = []
        self._tools_used: list[str] = []
        self._start_time: float = time.monotonic()
        self._model: str = ""
        self._tokens: dict[str, int] = {}
        self._cost_usd: float | None = None

    def handle(self, event: StreamEvent) -> None:
        """Handle a stream event according to the output format.

        Args:
            event: The stream event to format and output.
        """
        if self.format == "text":
            self._handle_text(event)
        elif self.format == "events":
            self._handle_events(event)
        elif self.format == "json":
            self._handle_json(event)

    def _handle_text(self, event: StreamEvent) -> None:
        """Handle event in text mode: print only text content."""
        if isinstance(event, TextEvent):
            self._write(event.text)
        elif isinstance(event, ToolUseEvent) and self.show_tools:
            tool_display = self._format_tool(event.tool_name, event.tool_input)
            self._writeln(tool_display)
        elif isinstance(event, ErrorEvent):
            self._writeln(f"\n[Error: {event.message}]")
        elif isinstance(event, DoneEvent):
            # Print a newline at the end
            self._writeln("")

    def _handle_events(self, event: StreamEvent) -> None:
        """Handle event in events mode: print each as JSON line."""
        event_dict = self._event_to_dict(event)
        self._writeln(json.dumps(event_dict, ensure_ascii=False))

    def _handle_json(self, event: StreamEvent) -> None:
        """Handle event in json mode: accumulate for final output."""
        if isinstance(event, SystemEvent):
            self._model = event.model
        elif isinstance(event, TextEvent):
            self._text_parts.append(event.text)
        elif isinstance(event, ToolUseEvent):
            if event.tool_name not in self._tools_used:
                self._tools_used.append(event.tool_name)
        elif isinstance(event, DoneEvent):
            self._tokens = event.tokens
            self._cost_usd = event.cost_usd
            # Output the final accumulated JSON
            result = {
                "text": "".join(self._text_parts),
                "model": self._model,
                "tokens": self._tokens,
                "cost_usd": self._cost_usd,
                "tools_used": self._tools_used,
                "duration_seconds": event.duration_seconds,
            }
            self._writeln(json.dumps(result, ensure_ascii=False, indent=2))

    def finalize(self) -> StreamResult:
        """Finalize and return the accumulated result.

        Returns:
            StreamResult with accumulated data.
        """
        elapsed = time.monotonic() - self._start_time
        return StreamResult(
            text="".join(self._text_parts),
            tokens=self._tokens,
            cost_usd=self._cost_usd,
            tools_used=self._tools_used,
            duration_seconds=elapsed,
        )

    def _event_to_dict(self, event: StreamEvent) -> dict[str, Any]:
        """Convert a StreamEvent to a plain dict for JSON serialization."""
        if isinstance(event, TextEvent):
            return {"type": "text", "content": event.text}
        elif isinstance(event, ToolUseEvent):
            return {
                "type": "tool_use",
                "tool": event.tool_name,
                "input": event.tool_input,
            }
        elif isinstance(event, ToolResultEvent):
            return {
                "type": "tool_result",
                "tool": event.tool_name,
                "output": event.output[:500],  # Truncate long outputs
            }
        elif isinstance(event, ErrorEvent):
            return {"type": "error", "message": event.message, "code": event.code}
        elif isinstance(event, SystemEvent):
            return {
                "type": "start",
                "model": event.model,
                "session_id": event.session_id,
            }
        elif isinstance(event, DoneEvent):
            return {
                "type": "done",
                "tokens": event.tokens,
                "cost_usd": event.cost_usd,
                "duration_seconds": event.duration_seconds,
            }
        else:
            return {"type": event.type}

    def _format_tool(self, name: str, tool_input: dict[str, Any]) -> str:
        """Format a tool use event for text display."""
        if self.color:
            # ANSI dim + tool name
            return f"\n\033[2m[Tool: {name}]\033[0m"
        return f"\n[Tool: {name}]"

    def _write(self, text: str) -> None:
        """Write text without newline."""
        self.output.write(text)
        self.output.flush()

    def _writeln(self, text: str) -> None:
        """Write text with newline."""
        self.output.write(text + "\n")
        self.output.flush()
