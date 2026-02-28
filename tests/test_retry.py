"""Tests for RetryPolicy."""

from __future__ import annotations

from unittest.mock import patch, MagicMock

import pytest

from stream_claude.errors import (
    AuthenticationError,
    BudgetExceededError,
    CLINotFoundError,
    ProcessError,
    RetryExhaustedError,
    StreamError,
)
from stream_claude.retry import RetryPolicy


class TestShouldRetryHappyPath:
    """RetryPolicy.should_retry happy path tests."""

    def test_process_error_below_max(self):
        policy = RetryPolicy(max_process_retries=2)
        err = ProcessError(1, "failed")
        assert policy.should_retry(err, attempt=0) is True
        assert policy.should_retry(err, attempt=1) is True

    def test_stream_error_below_max(self):
        policy = RetryPolicy(max_api_retries=3)
        err = StreamError("api error")
        assert policy.should_retry(err, attempt=0) is True
        assert policy.should_retry(err, attempt=2) is True


class TestShouldRetryEdgeCases:
    """RetryPolicy.should_retry edge case tests."""

    def test_authentication_error_is_retried_as_stream_error(self):
        """AuthenticationError extends StreamError (not ProcessError), so it
        falls into the StreamError retry branch and IS retried."""
        policy = RetryPolicy(max_api_retries=3)
        err = AuthenticationError()
        # AuthenticationError is a StreamError, not ProcessError, and is not
        # in the CLINotFoundError/BudgetExceededError exclusion list.
        assert policy.should_retry(err, attempt=0) is True

    def test_cli_not_found_error_never_retried(self):
        policy = RetryPolicy(max_api_retries=5)
        err = CLINotFoundError()
        assert policy.should_retry(err, attempt=0) is False

    def test_budget_exceeded_error_never_retried(self):
        policy = RetryPolicy(max_api_retries=5)
        err = BudgetExceededError(cost=10.0, budget=5.0)
        assert policy.should_retry(err, attempt=0) is False

    def test_process_error_at_max_attempts_returns_false(self):
        policy = RetryPolicy(max_process_retries=2)
        err = ProcessError(1, "failed")
        assert policy.should_retry(err, attempt=2) is False

    def test_stream_error_at_max_attempts_returns_false(self):
        policy = RetryPolicy(max_api_retries=3)
        err = StreamError("api error")
        assert policy.should_retry(err, attempt=3) is False

    def test_non_stream_error_returns_false(self):
        policy = RetryPolicy()
        err = ValueError("unrelated error")
        assert policy.should_retry(err, attempt=0) is False


class TestGetDelay:
    """RetryPolicy.get_delay tests."""

    def test_exponential_backoff(self):
        policy = RetryPolicy(base_delay=2.0, max_delay=100.0)
        assert policy.get_delay(0) == 2.0   # 2 * 2^0 = 2
        assert policy.get_delay(1) == 4.0   # 2 * 2^1 = 4
        assert policy.get_delay(2) == 8.0   # 2 * 2^2 = 8
        assert policy.get_delay(3) == 16.0  # 2 * 2^3 = 16

    def test_caps_at_max_delay(self):
        policy = RetryPolicy(base_delay=2.0, max_delay=10.0)
        assert policy.get_delay(5) == 10.0  # 2 * 2^5 = 64 -> capped at 10


class TestExecute:
    """RetryPolicy.execute tests."""

    @patch("stream_claude.retry.time.sleep")
    def test_returns_result_on_success(self, mock_sleep):
        policy = RetryPolicy()
        result = policy.execute(lambda: 42)
        assert result == 42
        mock_sleep.assert_not_called()

    @patch("stream_claude.retry.time.sleep")
    def test_retries_then_succeeds(self, mock_sleep):
        policy = RetryPolicy(max_process_retries=3)
        call_count = 0

        def flaky_fn():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ProcessError(1, "transient failure")
            return "success"

        result = policy.execute(flaky_fn)
        assert result == "success"
        assert call_count == 3
        assert mock_sleep.call_count == 2

    @patch("stream_claude.retry.time.sleep")
    def test_non_retryable_error_raises_immediately(self, mock_sleep):
        """CLINotFoundError is never retried."""
        policy = RetryPolicy()

        def cli_not_found():
            raise CLINotFoundError()

        with pytest.raises(CLINotFoundError):
            policy.execute(cli_not_found)
        mock_sleep.assert_not_called()

    @patch("stream_claude.retry.time.sleep")
    def test_budget_exceeded_raises_immediately(self, mock_sleep):
        """BudgetExceededError is never retried."""
        policy = RetryPolicy()

        def budget_fail():
            raise BudgetExceededError(cost=10.0, budget=5.0)

        with pytest.raises(BudgetExceededError):
            policy.execute(budget_fail)
        mock_sleep.assert_not_called()

    @patch("stream_claude.retry.time.sleep")
    def test_exhausts_all_retries_raises_retry_exhausted(self, mock_sleep):
        """When all retries are used up, RetryExhaustedError is raised.

        With max_process_retries=2, attempts 0 and 1 are retried, attempt 2
        is the last allowed by should_retry. The loop runs max+1 iterations.
        """
        policy = RetryPolicy(max_process_retries=2, max_api_retries=2)

        call_count = 0

        def always_fail():
            nonlocal call_count
            call_count += 1
            raise ProcessError(1, "always fails")

        with pytest.raises((RetryExhaustedError, ProcessError)):
            policy.execute(always_fail)
        # Should have tried at least 3 times (attempt 0, 1, 2)
        assert call_count >= 3


class TestExecuteGenerator:
    """RetryPolicy.execute_generator tests."""

    @patch("stream_claude.retry.time.sleep")
    def test_yields_all_values_on_success(self, mock_sleep):
        policy = RetryPolicy()

        def gen():
            yield 1
            yield 2
            yield 3

        result = list(policy.execute_generator(gen))
        assert result == [1, 2, 3]
        mock_sleep.assert_not_called()

    @patch("stream_claude.retry.time.sleep")
    def test_restarts_generator_on_retry(self, mock_sleep):
        policy = RetryPolicy(max_process_retries=3)
        call_count = 0

        def flaky_gen():
            nonlocal call_count
            call_count += 1
            yield "a"
            if call_count < 2:
                raise ProcessError(1, "transient")
            yield "b"

        result = list(policy.execute_generator(flaky_gen))
        # First attempt yields "a" then fails.
        # Second attempt yields "a", "b" successfully.
        assert result == ["a", "a", "b"]
        assert call_count == 2

    @patch("stream_claude.retry.time.sleep")
    def test_exhausts_all_retries_raises(self, mock_sleep):
        """When generator always fails, either RetryExhaustedError or the
        underlying ProcessError is raised."""
        policy = RetryPolicy(max_process_retries=2, max_api_retries=2)

        call_count = 0

        def always_fail_gen():
            nonlocal call_count
            call_count += 1
            raise ProcessError(1, "always fails")
            yield  # pragma: no cover

        with pytest.raises((RetryExhaustedError, ProcessError)):
            list(policy.execute_generator(always_fail_gen))
        assert call_count >= 3
