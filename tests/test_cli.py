"""Tests for CLI entrypoint (click.testing)."""

from __future__ import annotations

import sys
from unittest.mock import MagicMock, patch, PropertyMock

import pytest
from click.testing import CliRunner

from stream_claude.cli import main, _read_stdin, _combine_prompt
from stream_claude.events import StreamResult, TextEvent, DoneEvent


@pytest.fixture
def runner():
    """Create a click test runner."""
    return CliRunner()


class TestCLIHappyPath:
    """CLI happy path tests."""

    @patch("stream_claude.cli.StreamCLI")
    def test_invoke_with_prompt(self, mock_cli_cls, runner):
        mock_cli = MagicMock()
        mock_cli.stream_text.return_value = iter(["Hello world"])
        mock_cli_cls.return_value = mock_cli

        result = runner.invoke(main, ["Hello"])
        assert result.exit_code == 0

    @patch("stream_claude.cli.StreamCLI")
    def test_invoke_with_model_flag(self, mock_cli_cls, runner):
        mock_cli = MagicMock()
        mock_cli.stream_text.return_value = iter(["Hi"])
        mock_cli_cls.return_value = mock_cli

        result = runner.invoke(main, ["--model", "opus", "Hello"])
        assert result.exit_code == 0

    @patch("stream_claude.cli.StreamCLI")
    def test_invoke_with_format_events(self, mock_cli_cls, runner):
        mock_cli = MagicMock()
        mock_cli.stream.return_value = iter([
            DoneEvent(type="done", tokens={"input": 0, "output": 0}),
        ])
        mock_cli_cls.return_value = mock_cli

        result = runner.invoke(main, ["--format", "events", "Hello"])
        assert result.exit_code == 0

    def test_invoke_with_version(self, runner):
        result = runner.invoke(main, ["--version"])
        assert result.exit_code == 0
        assert "0.1.0" in result.output


class TestCLIEdgeCases:
    """CLI edge case tests."""

    def test_no_prompt_and_no_stdin_shows_error(self, runner):
        result = runner.invoke(main, [])
        assert result.exit_code != 0

    @patch("stream_claude.cli.StreamCLI")
    def test_no_color_flag(self, mock_cli_cls, runner):
        mock_cli = MagicMock()
        mock_cli.stream_text.return_value = iter(["Hi"])
        mock_cli_cls.return_value = mock_cli

        result = runner.invoke(main, ["--no-color", "Hello"])
        assert result.exit_code == 0

    @patch("stream_claude.cli.StreamCLI")
    def test_verbose_flag(self, mock_cli_cls, runner):
        mock_cli = MagicMock()
        mock_cli.stream_text.return_value = iter(["Hi"])
        mock_cli_cls.return_value = mock_cli

        result = runner.invoke(main, ["--verbose", "Hello"])
        assert result.exit_code == 0

    @patch("stream_claude.cli.StreamCLI")
    def test_no_retry_flag(self, mock_cli_cls, runner):
        mock_cli = MagicMock()
        mock_cli.stream_text.return_value = iter(["Hi"])
        mock_cli_cls.return_value = mock_cli

        result = runner.invoke(main, ["--no-retry", "Hello"])
        assert result.exit_code == 0


class TestSessionOptions:
    """Tests for session-related CLI options (--resume, --continue, --session-id)."""

    @patch("stream_claude.cli.StreamCLI")
    def test_resume_option(self, mock_cli_cls, runner):
        """--resume sess-abc should pass resume='sess-abc' to StreamCLI."""
        mock_cli = MagicMock()
        mock_cli.stream_text.return_value = iter(["Hi"])
        mock_cli_cls.return_value = mock_cli

        result = runner.invoke(main, ["--resume", "sess-abc", "Hello"])
        assert result.exit_code == 0, f"CLI failed: {result.output}"
        mock_cli_cls.assert_called_once()
        call_kwargs = mock_cli_cls.call_args[1]
        assert call_kwargs["resume"] == "sess-abc"

    @patch("stream_claude.cli.StreamCLI")
    def test_resume_short_flag(self, mock_cli_cls, runner):
        """-r sess-abc should pass resume='sess-abc' to StreamCLI."""
        mock_cli = MagicMock()
        mock_cli.stream_text.return_value = iter(["Hi"])
        mock_cli_cls.return_value = mock_cli

        result = runner.invoke(main, ["-r", "sess-abc", "Hello"])
        assert result.exit_code == 0, f"CLI failed: {result.output}"
        mock_cli_cls.assert_called_once()
        call_kwargs = mock_cli_cls.call_args[1]
        assert call_kwargs["resume"] == "sess-abc"

    @patch("stream_claude.cli.StreamCLI")
    def test_continue_flag(self, mock_cli_cls, runner):
        """--continue should pass continue_conversation=True to StreamCLI."""
        mock_cli = MagicMock()
        mock_cli.stream_text.return_value = iter(["Hi"])
        mock_cli_cls.return_value = mock_cli

        result = runner.invoke(main, ["--continue", "Hello"])
        assert result.exit_code == 0, f"CLI failed: {result.output}"
        mock_cli_cls.assert_called_once()
        call_kwargs = mock_cli_cls.call_args[1]
        assert call_kwargs["continue_conversation"] is True

    @patch("stream_claude.cli.StreamCLI")
    def test_continue_short_flag(self, mock_cli_cls, runner):
        """-c should pass continue_conversation=True to StreamCLI."""
        mock_cli = MagicMock()
        mock_cli.stream_text.return_value = iter(["Hi"])
        mock_cli_cls.return_value = mock_cli

        result = runner.invoke(main, ["-c", "Hello"])
        assert result.exit_code == 0, f"CLI failed: {result.output}"
        mock_cli_cls.assert_called_once()
        call_kwargs = mock_cli_cls.call_args[1]
        assert call_kwargs["continue_conversation"] is True

    @patch("stream_claude.cli.StreamCLI")
    def test_session_id_option(self, mock_cli_cls, runner):
        """--session-id sess-xyz should pass session_id='sess-xyz' to StreamCLI."""
        mock_cli = MagicMock()
        mock_cli.stream_text.return_value = iter(["Hi"])
        mock_cli_cls.return_value = mock_cli

        result = runner.invoke(main, ["--session-id", "sess-xyz", "Hello"])
        assert result.exit_code == 0, f"CLI failed: {result.output}"
        mock_cli_cls.assert_called_once()
        call_kwargs = mock_cli_cls.call_args[1]
        assert call_kwargs["session_id"] == "sess-xyz"

    @patch("stream_claude.cli.StreamCLI")
    def test_no_session_options_by_default(self, mock_cli_cls, runner):
        """Without session flags, session_id/resume/continue_conversation should be absent or default."""
        mock_cli = MagicMock()
        mock_cli.stream_text.return_value = iter(["Hi"])
        mock_cli_cls.return_value = mock_cli

        result = runner.invoke(main, ["Hello"])
        assert result.exit_code == 0, f"CLI failed: {result.output}"
        mock_cli_cls.assert_called_once()
        call_kwargs = mock_cli_cls.call_args[1]
        # These keys should either not be present or be None/False
        assert call_kwargs.get("resume") is None
        assert call_kwargs.get("session_id") is None
        assert call_kwargs.get("continue_conversation") in (None, False)


class TestReadStdin:
    """_read_stdin tests."""

    def test_stdin_is_tty_returns_none(self):
        with patch.object(sys, "stdin") as mock_stdin:
            mock_stdin.isatty.return_value = True
            assert _read_stdin() is None


class TestCombinePrompt:
    """_combine_prompt tests."""

    def test_both_stdin_and_prompt_combined(self):
        result = _combine_prompt("summarize this", "piped content")
        assert "piped content" in result
        assert "summarize this" in result

    def test_only_prompt(self):
        result = _combine_prompt("hello", None)
        assert result == "hello"

    def test_only_stdin(self):
        result = _combine_prompt(None, "stdin content")
        assert result == "stdin content"

    def test_neither_raises_usage_error(self):
        import click
        with pytest.raises(click.UsageError):
            _combine_prompt(None, None)
