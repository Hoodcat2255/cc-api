"""stream-claude error types."""

from __future__ import annotations


class StreamError(Exception):
    """Base error for all stream-claude errors."""

    def __init__(self, message: str, *, details: str | None = None) -> None:
        super().__init__(message)
        self.details = details


class CLINotFoundError(StreamError):
    """Claude Code CLI is not installed or not found in PATH."""

    def __init__(self) -> None:
        super().__init__(
            "Claude Code CLI ('claude') not found. "
            "Install it with: npm install -g @anthropic-ai/claude-code"
        )


class ProcessError(StreamError):
    """Subprocess exited with a non-zero exit code."""

    def __init__(
        self,
        exit_code: int,
        stderr: str = "",
        *,
        details: str | None = None,
    ) -> None:
        self.exit_code = exit_code
        self.stderr = stderr
        msg = f"Claude CLI process exited with code {exit_code}"
        if stderr:
            msg += f": {stderr[:500]}"
        super().__init__(msg, details=details)


class AuthenticationError(StreamError):
    """Authentication failed."""

    def __init__(self, stderr: str = "") -> None:
        super().__init__(
            "Authentication failed. Run 'claude auth login' or set ANTHROPIC_API_KEY.",
            details=stderr,
        )


class BudgetExceededError(StreamError):
    """Budget limit exceeded."""

    def __init__(self, cost: float, budget: float) -> None:
        self.cost = cost
        self.budget = budget
        super().__init__(
            f"Budget exceeded: ${cost:.4f} > ${budget:.4f}"
        )


class TimeoutError(StreamError):
    """Operation timed out."""

    def __init__(self, kind: str, seconds: float) -> None:
        self.kind = kind
        self.seconds = seconds
        super().__init__(
            f"Timeout ({kind}): exceeded {seconds:.0f}s"
        )


class RetryExhaustedError(StreamError):
    """All retry attempts exhausted."""

    def __init__(self, attempts: int, last_error: Exception | None = None) -> None:
        self.attempts = attempts
        self.last_error = last_error
        msg = f"All {attempts} retry attempts exhausted"
        if last_error:
            msg += f". Last error: {last_error}"
        super().__init__(msg)


class ParseError(StreamError):
    """Failed to parse NDJSON line."""

    def __init__(self, line: str, error: Exception) -> None:
        self.line = line
        self.parse_error = error
        super().__init__(
            f"Failed to parse NDJSON: {error}",
            details=line[:200],
        )
