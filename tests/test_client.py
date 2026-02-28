"""Tests for StreamCLI client (unit tests with mocked subprocess)."""

from __future__ import annotations

import json
import subprocess
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from stream_claude.client import StreamCLI
from stream_claude.cost import CostTracker
from stream_claude.errors import (
    AuthenticationError,
    CLINotFoundError,
    ProcessError,
)
from stream_claude.events import (
    DoneEvent,
    StreamEvent,
    StreamResult,
    SystemEvent,
    TextEvent,
)


def _ndjson_bytes(events: list[dict[str, Any]]) -> list[bytes]:
    """Convert event dicts to NDJSON byte lines."""
    return [json.dumps(e).encode() + b"\n" for e in events]


def _make_mock_popen(
    lines: list[bytes],
    returncode: int = 0,
    stderr: bytes = b"",
):
    """Create a mock Popen that yields given lines from stdout.

    Does NOT use spec=subprocess.Popen to avoid InvalidSpecError
    when subprocess.Popen is itself patched.
    """
    proc = MagicMock()
    proc.returncode = returncode
    proc.pid = 12345
    proc.stdout = iter(lines)
    proc.stderr = MagicMock()
    proc.stderr.read.return_value = stderr
    proc.poll.return_value = returncode
    proc.wait.return_value = returncode
    return proc


class TestBuildCommand:
    """StreamCLI._build_command tests."""

    @patch("shutil.which", return_value="/usr/local/bin/claude")
    def test_minimal_args(self, mock_which):
        cli = StreamCLI()
        cmd = cli._build_command("Hello")
        assert cmd[0] == "/usr/local/bin/claude"
        assert "-p" in cmd
        assert "Hello" in cmd
        assert "--output-format" in cmd
        assert "stream-json" in cmd
        assert "--no-session-persistence" in cmd

    @patch("shutil.which", return_value="/usr/local/bin/claude")
    def test_all_options(self, mock_which):
        cli = StreamCLI(
            model="opus",
            system_prompt="You are helpful",
            max_budget_usd=5.0,
            allowed_tools=["Read", "Write"],
            permission_mode="plan",
            effort="high",
            include_partial_messages=True,
            no_session_persistence=True,
        )
        cmd = cli._build_command("Test")
        assert "--model" in cmd
        assert "opus" in cmd
        assert "--system-prompt" in cmd
        assert "You are helpful" in cmd
        assert "--max-budget-usd" in cmd
        assert "5.0" in cmd
        assert "--allowedTools" in cmd
        assert "Read,Write" in cmd
        assert "--permission-mode" in cmd
        assert "plan" in cmd
        assert "--effort" in cmd
        assert "high" in cmd
        assert "--include-partial-messages" in cmd
        assert "--no-session-persistence" in cmd


class TestFindCLI:
    """StreamCLI._find_cli tests."""

    @patch("shutil.which", return_value=None)
    def test_cli_not_found_raises_error(self, mock_which):
        cli = StreamCLI()
        with pytest.raises(CLINotFoundError):
            cli._find_cli()

    @patch("shutil.which", return_value="/usr/local/bin/claude")
    def test_cli_found_returns_path(self, mock_which):
        path = StreamCLI()._find_cli()
        assert path == "/usr/local/bin/claude"


class TestStream:
    """StreamCLI.stream tests."""

    @patch("shutil.which", return_value="/usr/local/bin/claude")
    @patch("subprocess.Popen")
    def test_stream_yields_events(self, mock_popen_cls, mock_which):
        events = [
            {"type": "system", "session_id": "s1", "model": "sonnet"},
            {
                "type": "assistant",
                "message": {"content": [{"type": "text", "text": "Hi"}]},
            },
            {
                "type": "result",
                "total_cost_usd": 0.01,
                "usage": {
                    "input_tokens": 100,
                    "output_tokens": 50,
                    "cache_creation_input_tokens": 0,
                    "cache_read_input_tokens": 0,
                },
                "duration_ms": 1000,
                "num_turns": 1,
            },
        ]
        mock_proc = _make_mock_popen(_ndjson_bytes(events))
        mock_popen_cls.return_value = mock_proc

        cli = StreamCLI(retry=False)
        collected = list(cli.stream("Hello"))
        assert len(collected) == 3
        assert isinstance(collected[0], SystemEvent)
        assert isinstance(collected[1], TextEvent)
        assert isinstance(collected[2], DoneEvent)

    @patch("shutil.which", return_value="/usr/local/bin/claude")
    @patch("subprocess.Popen")
    @patch("stream_claude.retry.time.sleep")
    def test_stream_with_retry(self, mock_sleep, mock_popen_cls, mock_which):
        """When first call fails and second succeeds, stream retries."""
        # First process: exits with error
        fail_proc = _make_mock_popen([], returncode=1, stderr=b"transient error")
        fail_proc.poll.return_value = 1

        # Second process: succeeds
        success_events = [
            {"type": "system", "session_id": "s1", "model": "sonnet"},
            {"type": "result", "usage": {"input_tokens": 0, "output_tokens": 0}},
        ]
        success_proc = _make_mock_popen(_ndjson_bytes(success_events))

        mock_popen_cls.side_effect = [fail_proc, success_proc]

        cli = StreamCLI(retry=True, max_retries=3)
        collected = list(cli.stream("Hello"))
        assert len(collected) >= 1


class TestStreamText:
    """StreamCLI.stream_text tests."""

    @patch("shutil.which", return_value="/usr/local/bin/claude")
    @patch("subprocess.Popen")
    def test_yields_text_strings(self, mock_popen_cls, mock_which):
        events = [
            {
                "type": "assistant",
                "message": {"content": [{"type": "text", "text": "Hello"}]},
            },
            {
                "type": "assistant",
                "message": {"content": [{"type": "text", "text": " world"}]},
            },
            {"type": "result"},
        ]
        mock_proc = _make_mock_popen(_ndjson_bytes(events))
        mock_popen_cls.return_value = mock_proc

        cli = StreamCLI(retry=False)
        chunks = list(cli.stream_text("Test"))
        assert "Hello" in chunks
        assert " world" in chunks


class TestAsk:
    """StreamCLI.ask tests."""

    @patch("shutil.which", return_value="/usr/local/bin/claude")
    @patch("subprocess.Popen")
    def test_returns_stream_result(self, mock_popen_cls, mock_which):
        events = [
            {"type": "system", "session_id": "s1", "model": "sonnet"},
            {
                "type": "assistant",
                "message": {"content": [{"type": "text", "text": "Hello!"}]},
            },
            {
                "type": "result",
                "total_cost_usd": 0.01,
                "usage": {
                    "input_tokens": 100,
                    "output_tokens": 50,
                    "cache_creation_input_tokens": 0,
                    "cache_read_input_tokens": 0,
                },
                "duration_ms": 2000,
                "num_turns": 1,
            },
        ]
        mock_proc = _make_mock_popen(_ndjson_bytes(events))
        mock_popen_cls.return_value = mock_proc

        cli = StreamCLI(retry=False)
        result = cli.ask("Test")
        assert isinstance(result, StreamResult)
        assert result.text == "Hello!"
        assert result.cost_usd == 0.01


class TestCostTrackerProperty:
    """StreamCLI.cost_tracker tests."""

    def test_cost_tracker_property(self):
        cli = StreamCLI()
        assert isinstance(cli.cost_tracker, CostTracker)


class TestSessionParameters:
    """Tests for session_id, resume, and continue_conversation parameters."""

    @patch("shutil.which", return_value="/usr/local/bin/claude")
    def test_session_id_in_command(self, mock_which):
        """session_id should add --session-id flag to command."""
        cli = StreamCLI(session_id="sess-abc")
        cmd = cli._build_command("Hello")
        idx = cmd.index("--session-id")
        assert cmd[idx + 1] == "sess-abc"

    @patch("shutil.which", return_value="/usr/local/bin/claude")
    def test_resume_with_session_id_string(self, mock_which):
        """resume with a string value should add --resume <session-id>."""
        cli = StreamCLI(resume="sess-abc")
        cmd = cli._build_command("Hello")
        idx = cmd.index("--resume")
        assert cmd[idx + 1] == "sess-abc"

    @patch("shutil.which", return_value="/usr/local/bin/claude")
    def test_resume_true_flag(self, mock_which):
        """resume=True should add bare --resume without a value."""
        cli = StreamCLI(resume=True)
        cmd = cli._build_command("Hello")
        assert "--resume" in cmd
        # --resume should be a bare flag, not followed by "True"
        idx = cmd.index("--resume")
        if idx + 1 < len(cmd):
            assert cmd[idx + 1] != "True"

    @patch("shutil.which", return_value="/usr/local/bin/claude")
    def test_continue_conversation_flag(self, mock_which):
        """continue_conversation=True should add --continue flag."""
        cli = StreamCLI(continue_conversation=True)
        cmd = cli._build_command("Hello")
        assert "--continue" in cmd

    @patch("shutil.which", return_value="/usr/local/bin/claude")
    def test_resume_disables_no_session_persistence(self, mock_which):
        """When resume is set, --no-session-persistence should be omitted."""
        cli = StreamCLI(resume="sess-abc")
        cmd = cli._build_command("Hello")
        assert "--no-session-persistence" not in cmd

    @patch("shutil.which", return_value="/usr/local/bin/claude")
    def test_continue_disables_no_session_persistence(self, mock_which):
        """When continue_conversation=True, --no-session-persistence should be omitted."""
        cli = StreamCLI(continue_conversation=True)
        cmd = cli._build_command("Hello")
        assert "--no-session-persistence" not in cmd

    @patch("shutil.which", return_value="/usr/local/bin/claude")
    def test_session_id_alone_keeps_no_session_persistence(self, mock_which):
        """session_id alone should not disable --no-session-persistence."""
        cli = StreamCLI(session_id="sess-abc")
        cmd = cli._build_command("Hello")
        assert "--no-session-persistence" in cmd

    @patch("shutil.which", return_value="/usr/local/bin/claude")
    def test_no_session_params_by_default(self, mock_which):
        """Default StreamCLI should not include session/resume/continue flags."""
        cli = StreamCLI()
        cmd = cli._build_command("Hello")
        assert "--session-id" not in cmd
        assert "--resume" not in cmd
        assert "--continue" not in cmd


class TestSessionPerCallAndResult:
    """Tests for per-call session overrides and StreamResult.session_id."""

    @patch("shutil.which", return_value="/usr/local/bin/claude")
    @patch("subprocess.Popen")
    def test_stream_per_call_resume_override(self, mock_popen_cls, mock_which):
        """Per-call resume= kwarg should add --resume to the command."""
        events = [
            {"type": "system", "session_id": "s1", "model": "sonnet"},
            {"type": "result", "usage": {"input_tokens": 0, "output_tokens": 0}},
        ]
        mock_proc = _make_mock_popen(_ndjson_bytes(events))
        mock_popen_cls.return_value = mock_proc

        cli = StreamCLI(retry=False)
        list(cli.stream("Hello", resume="sess-xyz"))

        called_cmd = mock_popen_cls.call_args[0][0]
        assert "--resume" in called_cmd
        assert "sess-xyz" in called_cmd

    @patch("shutil.which", return_value="/usr/local/bin/claude")
    @patch("subprocess.Popen")
    def test_stream_per_call_continue_override(self, mock_popen_cls, mock_which):
        """Per-call continue_conversation=True should add --continue to the command."""
        events = [
            {"type": "system", "session_id": "s1", "model": "sonnet"},
            {"type": "result", "usage": {"input_tokens": 0, "output_tokens": 0}},
        ]
        mock_proc = _make_mock_popen(_ndjson_bytes(events))
        mock_popen_cls.return_value = mock_proc

        cli = StreamCLI(retry=False)
        list(cli.stream("Hello", continue_conversation=True))

        called_cmd = mock_popen_cls.call_args[0][0]
        assert "--continue" in called_cmd

    @patch("shutil.which", return_value="/usr/local/bin/claude")
    @patch("subprocess.Popen")
    def test_stream_per_call_session_id_override(self, mock_popen_cls, mock_which):
        """Per-call session_id= should override instance-level session_id."""
        events = [
            {"type": "system", "session_id": "s1", "model": "sonnet"},
            {"type": "result", "usage": {"input_tokens": 0, "output_tokens": 0}},
        ]
        mock_proc = _make_mock_popen(_ndjson_bytes(events))
        mock_popen_cls.return_value = mock_proc

        cli = StreamCLI(session_id="default-session", retry=False)
        list(cli.stream("Hello", session_id="override-session"))

        called_cmd = mock_popen_cls.call_args[0][0]
        idx = called_cmd.index("--session-id")
        assert called_cmd[idx + 1] == "override-session"
        assert "default-session" not in called_cmd

    @patch("shutil.which", return_value="/usr/local/bin/claude")
    @patch("subprocess.Popen")
    def test_ask_returns_session_id_from_system_event(
        self, mock_popen_cls, mock_which
    ):
        """ask() should extract session_id from the system event into StreamResult."""
        events = [
            {"type": "system", "session_id": "sess-from-stream", "model": "sonnet"},
            {
                "type": "assistant",
                "message": {"content": [{"type": "text", "text": "Hi"}]},
            },
            {
                "type": "result",
                "total_cost_usd": 0.01,
                "usage": {"input_tokens": 100, "output_tokens": 50},
                "duration_ms": 1000,
                "num_turns": 1,
            },
        ]
        mock_proc = _make_mock_popen(_ndjson_bytes(events))
        mock_popen_cls.return_value = mock_proc

        cli = StreamCLI(retry=False)
        result = cli.ask("Hello")
        assert result.session_id == "sess-from-stream"

    @patch("shutil.which", return_value="/usr/local/bin/claude")
    @patch("subprocess.Popen")
    def test_ask_returns_empty_session_id_when_no_system_event(
        self, mock_popen_cls, mock_which
    ):
        """ask() should return empty session_id when no system event is present."""
        events = [
            {
                "type": "result",
                "total_cost_usd": 0.01,
                "usage": {"input_tokens": 100, "output_tokens": 50},
                "duration_ms": 1000,
                "num_turns": 1,
            },
        ]
        mock_proc = _make_mock_popen(_ndjson_bytes(events))
        mock_popen_cls.return_value = mock_proc

        cli = StreamCLI(retry=False)
        result = cli.ask("Hello")
        assert result.session_id == ""


class TestClassifyStderrError:
    """StreamCLI._classify_stderr_error tests."""

    def test_auth_in_stderr(self):
        cli = StreamCLI()
        err = cli._classify_stderr_error(1, "authentication failed: unauthorized")
        assert isinstance(err, AuthenticationError)

    def test_login_in_stderr(self):
        cli = StreamCLI()
        err = cli._classify_stderr_error(1, "please login first")
        assert isinstance(err, AuthenticationError)

    def test_generic_stderr(self):
        cli = StreamCLI()
        err = cli._classify_stderr_error(1, "something broke")
        assert isinstance(err, ProcessError)
        assert not isinstance(err, AuthenticationError)
        assert err.exit_code == 1


class TestCleanupProcess:
    """StreamCLI._cleanup_process tests."""

    def test_running_process_gets_terminated(self):
        cli = StreamCLI()
        proc = MagicMock()
        proc.poll.return_value = None  # Still running
        proc.returncode = 0
        proc.wait.return_value = 0
        proc.stderr = MagicMock()
        proc.stderr.read.return_value = b""

        # After terminate, simulate process ending
        def side_effect_wait(timeout=None):
            proc.poll.return_value = 0
            return 0

        proc.wait.side_effect = side_effect_wait

        # Should not raise since returncode is 0
        cli._cleanup_process(proc)
        proc.terminate.assert_called_once()

    def test_nonzero_exit_code_raises_process_error(self):
        cli = StreamCLI()
        proc = MagicMock()
        proc.poll.return_value = 1
        proc.returncode = 1
        proc.stderr = MagicMock()
        proc.stderr.read.return_value = b"error output"

        with pytest.raises(ProcessError) as exc_info:
            cli._cleanup_process(proc)
        assert exc_info.value.exit_code == 1
