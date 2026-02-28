"""Process watchdog for timeout management."""

from __future__ import annotations

import logging
import subprocess
import threading
import time
from typing import Any

from stream_claude.errors import TimeoutError

logger = logging.getLogger(__name__)


class ProcessWatchdog:
    """Monitor a subprocess for various timeout conditions.

    Tracks idle time (time since last event) and total elapsed time.
    Kills the process if any timeout is exceeded.

    Args:
        process: The subprocess to monitor.
        first_event_timeout: Max seconds to wait for the first event (default 60).
        idle_timeout: Max seconds between events (default 120).
        total_timeout: Max total seconds for the request (default 300).
    """

    def __init__(
        self,
        process: subprocess.Popen[Any],
        *,
        first_event_timeout: float = 60,
        idle_timeout: float = 120,
        total_timeout: float = 300,
    ) -> None:
        self.process = process
        self.first_event_timeout = first_event_timeout
        self.idle_timeout = idle_timeout
        self.total_timeout = total_timeout

        self._start_time: float = time.monotonic()
        self._last_event_time: float = self._start_time
        self._first_event_received: bool = False
        self._stopped: bool = False
        self._timer: threading.Timer | None = None
        self._lock = threading.Lock()

        # Start the watchdog timer
        self._schedule_check()

    def feed(self) -> None:
        """Signal that an event was received. Resets the idle timer."""
        with self._lock:
            now = time.monotonic()
            self._last_event_time = now
            if not self._first_event_received:
                self._first_event_received = True
                logger.debug(
                    "First event received after %.1fs",
                    now - self._start_time,
                )

    def check(self) -> None:
        """Check for timeout conditions and kill process if exceeded.

        Raises:
            TimeoutError: If any timeout condition is met.
        """
        with self._lock:
            if self._stopped:
                return

            now = time.monotonic()
            elapsed = now - self._start_time

            # Check total timeout
            if elapsed > self.total_timeout:
                self._kill_process()
                raise TimeoutError("total", self.total_timeout)

            # Check first event timeout
            if not self._first_event_received:
                wait_time = now - self._start_time
                if wait_time > self.first_event_timeout:
                    self._kill_process()
                    raise TimeoutError("first_event", self.first_event_timeout)

            # Check idle timeout
            idle_time = now - self._last_event_time
            if self._first_event_received and idle_time > self.idle_timeout:
                self._kill_process()
                raise TimeoutError("idle", self.idle_timeout)

    def _schedule_check(self) -> None:
        """Schedule the next timeout check."""
        if self._stopped:
            return

        # Check every second
        self._timer = threading.Timer(1.0, self._timer_callback)
        self._timer.daemon = True
        self._timer.start()

    def _timer_callback(self) -> None:
        """Timer callback that checks timeouts and reschedules."""
        try:
            self.check()
        except TimeoutError:
            # Timeout occurred - process was killed in check()
            logger.warning("Watchdog timeout triggered")
            return

        # Schedule next check if still running
        if not self._stopped and self.process.poll() is None:
            self._schedule_check()

    def _kill_process(self) -> None:
        """Kill the monitored process."""
        if self.process.poll() is None:
            logger.warning("Watchdog killing process (pid=%d)", self.process.pid)
            try:
                self.process.terminate()
                try:
                    self.process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait()
            except OSError as exc:
                logger.error("Error killing process: %s", exc)

    def stop(self) -> None:
        """Stop the watchdog. Call this when streaming completes normally."""
        with self._lock:
            self._stopped = True
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None

    def __enter__(self) -> ProcessWatchdog:
        return self

    def __exit__(self, *args: Any) -> None:
        self.stop()
