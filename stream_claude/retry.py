"""Retry logic with exponential backoff."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Generator
from typing import Any, TypeVar

from stream_claude.errors import ProcessError, RetryExhaustedError, StreamError

logger = logging.getLogger(__name__)

T = TypeVar("T")


class RetryPolicy:
    """Configurable retry policy with exponential backoff.

    Args:
        max_process_retries: Max retries for process errors (default 2).
        max_api_retries: Max retries for API/stream errors (default 3).
        base_delay: Base delay in seconds for exponential backoff (default 2.0).
        max_delay: Maximum delay in seconds (default 30.0).
    """

    def __init__(
        self,
        *,
        max_process_retries: int = 2,
        max_api_retries: int = 3,
        base_delay: float = 2.0,
        max_delay: float = 30.0,
    ) -> None:
        self.max_process_retries = max_process_retries
        self.max_api_retries = max_api_retries
        self.base_delay = base_delay
        self.max_delay = max_delay

    def should_retry(self, error: Exception, attempt: int) -> bool:
        """Determine if an error should be retried.

        Args:
            error: The exception that occurred.
            attempt: Current attempt number (0-based).

        Returns:
            True if the operation should be retried.
        """
        if isinstance(error, ProcessError):
            # Retry process errors up to max_process_retries
            # But not authentication errors
            from stream_claude.errors import AuthenticationError
            if isinstance(error, AuthenticationError):
                return False
            return attempt < self.max_process_retries

        if isinstance(error, StreamError):
            # Retry generic stream errors up to max_api_retries
            from stream_claude.errors import (
                BudgetExceededError,
                CLINotFoundError,
            )
            # Don't retry these
            if isinstance(error, (CLINotFoundError, BudgetExceededError)):
                return False
            return attempt < self.max_api_retries

        return False

    def get_delay(self, attempt: int) -> float:
        """Calculate delay before next retry using exponential backoff.

        Args:
            attempt: Current attempt number (0-based).

        Returns:
            Delay in seconds.
        """
        delay = self.base_delay * (2 ** attempt)
        return min(delay, self.max_delay)

    def execute(
        self,
        fn: Callable[[], T],
    ) -> T:
        """Execute a function with retry logic.

        Args:
            fn: The function to execute.

        Returns:
            The function's return value.

        Raises:
            RetryExhaustedError: If all retries are exhausted.
        """
        last_error: Exception | None = None

        for attempt in range(max(self.max_process_retries, self.max_api_retries) + 1):
            try:
                return fn()
            except Exception as exc:
                last_error = exc
                if not self.should_retry(exc, attempt):
                    raise

                delay = self.get_delay(attempt)
                logger.warning(
                    "Retry %d/%d after %.1fs (error: %s)",
                    attempt + 1,
                    self._max_retries_for(exc),
                    delay,
                    exc,
                )
                time.sleep(delay)

        raise RetryExhaustedError(
            attempts=attempt + 1,  # type: ignore[possibly-undefined]
            last_error=last_error,
        )

    def execute_generator(
        self,
        fn: Callable[[], Generator[T, None, None]],
    ) -> Generator[T, None, None]:
        """Execute a generator function with retry logic.

        If the generator raises a retryable error, the entire
        generator is restarted from the beginning.

        Args:
            fn: Factory function that creates the generator.

        Yields:
            Values from the generator.

        Raises:
            RetryExhaustedError: If all retries are exhausted.
        """
        last_error: Exception | None = None

        for attempt in range(max(self.max_process_retries, self.max_api_retries) + 1):
            try:
                yield from fn()
                return  # Generator completed successfully
            except Exception as exc:
                last_error = exc
                if not self.should_retry(exc, attempt):
                    raise

                delay = self.get_delay(attempt)
                logger.warning(
                    "Retry %d/%d after %.1fs (error: %s)",
                    attempt + 1,
                    self._max_retries_for(exc),
                    delay,
                    exc,
                )
                time.sleep(delay)

        raise RetryExhaustedError(
            attempts=attempt + 1,  # type: ignore[possibly-undefined]
            last_error=last_error,
        )

    def _max_retries_for(self, error: Exception) -> int:
        """Get the max retry count for a given error type."""
        if isinstance(error, ProcessError):
            return self.max_process_retries
        return self.max_api_retries
