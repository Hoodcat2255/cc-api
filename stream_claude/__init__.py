"""stream-claude: Python wrapper for Claude Code CLI streaming."""

from stream_claude.client import StreamCLI
from stream_claude.events import (
    StreamEvent,
    SystemEvent,
    TextEvent,
    ToolUseEvent,
    ToolResultEvent,
    ErrorEvent,
    DoneEvent,
    StreamResult,
)
from stream_claude.errors import (
    StreamError,
    CLINotFoundError,
    ProcessError,
    AuthenticationError,
    BudgetExceededError,
    TimeoutError as StreamTimeoutError,
    RetryExhaustedError,
)

__version__ = "0.1.0"

__all__ = [
    "StreamCLI",
    "StreamEvent",
    "SystemEvent",
    "TextEvent",
    "ToolUseEvent",
    "ToolResultEvent",
    "ErrorEvent",
    "DoneEvent",
    "StreamResult",
    "StreamError",
    "CLINotFoundError",
    "ProcessError",
    "AuthenticationError",
    "BudgetExceededError",
    "StreamTimeoutError",
    "RetryExhaustedError",
    "__version__",
]
