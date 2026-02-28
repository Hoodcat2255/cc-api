"""Tests for ProcessWatchdog."""

from __future__ import annotations

import subprocess
import time
from unittest.mock import MagicMock, patch

import pytest

from stream_claude.errors import TimeoutError
from stream_claude.watchdog import ProcessWatchdog


def _make_mock_process(poll_return=None, pid=12345):
    """Create a mock subprocess.Popen."""
    proc = MagicMock(spec=subprocess.Popen)
    proc.poll.return_value = poll_return
    proc.pid = pid
    proc.terminate = MagicMock()
    proc.kill = MagicMock()
    proc.wait = MagicMock(return_value=0)
    return proc


class TestWatchdogHappyPath:
    """ProcessWatchdog happy path tests."""

    def test_feed_resets_idle_timer(self):
        proc = _make_mock_process()
        wd = ProcessWatchdog(proc, idle_timeout=10, total_timeout=300)
        try:
            # Feed resets the timer
            wd.feed()
            # After feed, no timeout should occur for idle
            # Manually check - should not raise
            wd.check()
        finally:
            wd.stop()

    def test_stop_cancels_timer(self):
        proc = _make_mock_process()
        wd = ProcessWatchdog(proc, total_timeout=300)
        wd.stop()
        assert wd._stopped is True
        assert wd._timer is None

    def test_context_manager_enter_exit(self):
        proc = _make_mock_process()
        with ProcessWatchdog(proc, total_timeout=300) as wd:
            assert isinstance(wd, ProcessWatchdog)
            wd.feed()
        # After exit, should be stopped
        assert wd._stopped is True


class TestWatchdogTimeouts:
    """ProcessWatchdog timeout edge case tests."""

    def test_total_timeout_exceeded(self):
        proc = _make_mock_process()
        wd = ProcessWatchdog(proc, total_timeout=10)
        try:
            # Manipulate start time to simulate timeout
            wd._start_time = time.monotonic() - 20
            with pytest.raises(TimeoutError) as exc_info:
                wd.check()
            assert exc_info.value.kind == "total"
            assert exc_info.value.seconds == 10
        finally:
            wd.stop()

    def test_idle_timeout_exceeded(self):
        proc = _make_mock_process()
        wd = ProcessWatchdog(proc, idle_timeout=5, total_timeout=300)
        try:
            # Mark first event as received
            wd._first_event_received = True
            # Set last event time far in the past
            wd._last_event_time = time.monotonic() - 10
            with pytest.raises(TimeoutError) as exc_info:
                wd.check()
            assert exc_info.value.kind == "idle"
            assert exc_info.value.seconds == 5
        finally:
            wd.stop()

    def test_first_event_timeout(self):
        proc = _make_mock_process()
        wd = ProcessWatchdog(proc, first_event_timeout=5, total_timeout=300)
        try:
            # No first event received, and start time far in the past
            wd._start_time = time.monotonic() - 10
            with pytest.raises(TimeoutError) as exc_info:
                wd.check()
            assert exc_info.value.kind == "first_event"
            assert exc_info.value.seconds == 5
        finally:
            wd.stop()

    def test_process_already_terminated_no_kill_attempt(self):
        # Process already terminated (poll returns 0)
        proc = _make_mock_process(poll_return=0)
        wd = ProcessWatchdog(proc, total_timeout=10)
        try:
            wd._start_time = time.monotonic() - 20
            with pytest.raises(TimeoutError):
                wd.check()
            # Process was already terminated, so terminate should NOT be called
            proc.terminate.assert_not_called()
        finally:
            wd.stop()
