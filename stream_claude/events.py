"""Stream event type definitions."""

from __future__ import annotations

import time
from dataclasses import dataclass, field


@dataclass
class StreamEvent:
    """Base event from the Claude CLI stream."""
    type: str
    timestamp: float = field(default_factory=time.time)
    raw: dict = field(default_factory=dict, repr=False)


@dataclass
class SystemEvent(StreamEvent):
    """System initialization event."""
    session_id: str = ""
    model: str = ""


@dataclass
class TextEvent(StreamEvent):
    """Text content chunk from the assistant."""
    text: str = ""
    snapshot: str = ""  # Accumulated text so far


@dataclass
class ToolUseEvent(StreamEvent):
    """Tool invocation by the assistant."""
    tool_name: str = ""
    tool_input: dict = field(default_factory=dict)
    tool_use_id: str = ""


@dataclass
class ToolResultEvent(StreamEvent):
    """Result from a tool execution."""
    tool_name: str = ""
    output: str = ""
    tool_use_id: str = ""
    is_error: bool = False


@dataclass
class ErrorEvent(StreamEvent):
    """Error event from the stream."""
    message: str = ""
    code: str | None = None


@dataclass
class DoneEvent(StreamEvent):
    """Stream completion event."""
    text: str = ""
    tokens: dict = field(default_factory=dict)
    cost_usd: float | None = None
    duration_seconds: float = 0.0
    num_turns: int = 0
    model_usage: dict = field(default_factory=dict)


@dataclass
class StreamResult:
    """Aggregated result from a complete stream."""
    text: str = ""
    tokens: dict = field(default_factory=dict)
    cost_usd: float | None = None
    tools_used: list[str] = field(default_factory=list)
    duration_seconds: float = 0.0
    exit_code: int = 0
    num_turns: int = 0
    model_usage: dict = field(default_factory=dict)
    session_id: str = ""
