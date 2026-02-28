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
