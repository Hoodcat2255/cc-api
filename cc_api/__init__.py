"""cc-api: Python wrapper for Claude Code CLI streaming."""

from cc_api.client import StreamCLI
from cc_api.events import (
    StreamEvent,
    SystemEvent,
    TextEvent,
    ToolUseEvent,
    ToolResultEvent,
    ErrorEvent,
    DoneEvent,
    StreamResult,
)
from cc_api.errors import (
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
