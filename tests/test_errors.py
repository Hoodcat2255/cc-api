"""Tests for stream-claude error types."""

from __future__ import annotations

from stream_claude.errors import (
    AuthenticationError,
    BudgetExceededError,
    CLINotFoundError,
    ParseError,
    ProcessError,
    RetryExhaustedError,
    StreamError,
    TimeoutError,
)


class TestStreamError:
    """StreamError base class tests."""

    def test_message_and_details(self):
        err = StreamError("Something went wrong", details="extra info")
        assert str(err) == "Something went wrong"
        assert err.details == "extra info"

    def test_without_details(self):
        err = StreamError("Error occurred")
        assert err.details is None

    def test_is_exception(self):
        assert issubclass(StreamError, Exception)


class TestCLINotFoundError:
    """CLINotFoundError tests."""

    def test_descriptive_message(self):
        err = CLINotFoundError()
        assert "not found" in str(err).lower()
        assert "claude" in str(err).lower()

    def test_is_stream_error(self):
        assert issubclass(CLINotFoundError, StreamError)
        assert issubclass(CLINotFoundError, Exception)


class TestProcessError:
    """ProcessError tests."""

    def test_stores_exit_code_and_stderr(self):
        err = ProcessError(1, "something failed")
        assert err.exit_code == 1
        assert err.stderr == "something failed"

    def test_truncates_long_stderr(self):
        long_stderr = "x" * 1000
        err = ProcessError(1, long_stderr)
        # Message should truncate stderr to 500 chars
        assert len(str(err)) < len(long_stderr) + 100

    def test_empty_stderr(self):
        err = ProcessError(2)
        assert err.exit_code == 2
        assert err.stderr == ""

    def test_is_stream_error(self):
        assert issubclass(ProcessError, StreamError)


class TestAuthenticationError:
    """AuthenticationError tests."""

    def test_auth_specific_message(self):
        err = AuthenticationError()
        msg = str(err).lower()
        assert "auth" in msg

    def test_with_stderr_details(self):
        err = AuthenticationError("unauthorized access")
        assert err.details == "unauthorized access"

    def test_is_stream_error(self):
        assert issubclass(AuthenticationError, StreamError)


class TestBudgetExceededError:
    """BudgetExceededError tests."""

    def test_stores_cost_and_budget(self):
        err = BudgetExceededError(cost=1.50, budget=1.00)
        assert err.cost == 1.50
        assert err.budget == 1.00

    def test_message_includes_values(self):
        err = BudgetExceededError(cost=1.50, budget=1.00)
        msg = str(err)
        assert "1.50" in msg or "1.5" in msg
        assert "1.00" in msg or "1.0" in msg

    def test_is_stream_error(self):
        assert issubclass(BudgetExceededError, StreamError)


class TestTimeoutError:
    """TimeoutError tests."""

    def test_stores_kind_and_seconds(self):
        err = TimeoutError("idle", 120.0)
        assert err.kind == "idle"
        assert err.seconds == 120.0

    def test_message_format(self):
        err = TimeoutError("total", 300.0)
        msg = str(err)
        assert "total" in msg
        assert "300" in msg

    def test_is_stream_error(self):
        assert issubclass(TimeoutError, StreamError)


class TestRetryExhaustedError:
    """RetryExhaustedError tests."""

    def test_stores_attempts(self):
        err = RetryExhaustedError(attempts=3)
        assert err.attempts == 3
        assert err.last_error is None

    def test_stores_last_error(self):
        cause = ProcessError(1, "failed")
        err = RetryExhaustedError(attempts=3, last_error=cause)
        assert err.attempts == 3
        assert err.last_error is cause

    def test_message_includes_attempt_count(self):
        err = RetryExhaustedError(attempts=5)
        assert "5" in str(err)

    def test_is_stream_error(self):
        assert issubclass(RetryExhaustedError, StreamError)


class TestParseError:
    """ParseError tests."""

    def test_stores_line_and_parse_error(self):
        cause = ValueError("bad json")
        err = ParseError(line='{"broken', error=cause)
        assert err.line == '{"broken'
        assert err.parse_error is cause

    def test_message_includes_error(self):
        cause = ValueError("bad json")
        err = ParseError(line='{"broken', error=cause)
        assert "bad json" in str(err)

    def test_is_stream_error(self):
        assert issubclass(ParseError, StreamError)


class TestAllErrorsSubclassHierarchy:
    """Verify all errors are subclasses of StreamError and Exception."""

    def test_all_are_stream_error(self):
        error_classes = [
            CLINotFoundError,
            ProcessError,
            AuthenticationError,
            BudgetExceededError,
            TimeoutError,
            RetryExhaustedError,
            ParseError,
        ]
        for cls in error_classes:
            assert issubclass(cls, StreamError), f"{cls.__name__} is not a StreamError subclass"

    def test_all_are_exception(self):
        error_classes = [
            StreamError,
            CLINotFoundError,
            ProcessError,
            AuthenticationError,
            BudgetExceededError,
            TimeoutError,
            RetryExhaustedError,
            ParseError,
        ]
        for cls in error_classes:
            assert issubclass(cls, Exception), f"{cls.__name__} is not an Exception subclass"
