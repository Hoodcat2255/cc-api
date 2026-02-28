"""CLI entrypoint for stream-claude."""

from __future__ import annotations

import sys
import logging
from typing import Any

import click

from stream_claude.client import StreamCLI
from stream_claude.config import ConfigManager
from stream_claude.events import (
    DoneEvent,
    ErrorEvent,
    StreamEvent,
    TextEvent,
    ToolUseEvent,
)
from stream_claude.formatter import OutputFormatter


def _setup_logging(verbose: bool) -> None:
    """Configure logging based on verbosity."""
    level = logging.DEBUG if verbose else logging.WARNING
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(name)s %(levelname)s: %(message)s",
        stream=sys.stderr,
    )


def _read_stdin() -> str | None:
    """Read stdin if it's piped (not a terminal).

    Returns:
        Stdin content as string, or None if stdin is a terminal.
    """
    if sys.stdin.isatty():
        return None
    try:
        content = sys.stdin.read()
        return content if content.strip() else None
    except Exception:
        return None


def _combine_prompt(prompt: str | None, stdin_content: str | None) -> str:
    """Combine stdin content with the prompt argument.

    Args:
        prompt: The user-provided prompt (may be None).
        stdin_content: Content read from stdin (may be None).

    Returns:
        Combined prompt string.
    """
    parts: list[str] = []
    if stdin_content:
        parts.append(stdin_content)
    if prompt:
        parts.append(prompt)

    if not parts:
        raise click.UsageError(
            "No prompt provided. Pass a prompt as an argument or pipe input via stdin."
        )

    return "\n\n".join(parts)


@click.command(
    name="stream-claude",
    help="Stream responses from Claude Code CLI.",
)
@click.argument("prompt", required=False, default=None)
@click.option(
    "--model", "-m",
    help="Model name (e.g., sonnet, opus, haiku).",
)
@click.option(
    "--system", "-s",
    "system_prompt",
    help="System prompt.",
)
@click.option(
    "--budget", "-b",
    "max_budget_usd",
    type=float,
    help="Maximum budget in USD.",
)
@click.option(
    "--tools", "-t",
    "allowed_tools",
    help="Comma-separated list of allowed tools.",
)
@click.option(
    "--format", "-f",
    "output_format",
    type=click.Choice(["text", "events", "json"]),
    default=None,
    help="Output format (default: text).",
)
@click.option(
    "--timeout",
    type=float,
    help="Total timeout in seconds.",
)
@click.option(
    "--cwd", "-C",
    help="Working directory for Claude CLI.",
)
@click.option(
    "--permission-mode",
    type=click.Choice(["default", "acceptEdits", "plan", "dontAsk", "bypassPermissions"]),
    help="Permission mode.",
)
@click.option(
    "--effort",
    type=click.Choice(["low", "medium", "high"]),
    help="Effort level.",
)
@click.option(
    "--no-color",
    is_flag=True,
    default=False,
    help="Disable colored output.",
)
@click.option(
    "--show-tools/--hide-tools",
    default=True,
    help="Show/hide tool usage events (default: show).",
)
@click.option(
    "--verbose", "-v",
    is_flag=True,
    default=False,
    help="Enable verbose logging.",
)
@click.option(
    "--no-retry",
    is_flag=True,
    default=False,
    help="Disable automatic retry on errors.",
)
@click.option(
    "--partial",
    "include_partial",
    is_flag=True,
    default=False,
    help="Include partial message chunks.",
)
@click.option(
    "--resume", "-r",
    help="Resume a previous session by session ID.",
)
@click.option(
    "--continue", "-c",
    "continue_conversation",
    is_flag=True,
    default=False,
    help="Continue the most recent conversation.",
)
@click.option(
    "--session-id",
    help="Use a specific session ID.",
)
@click.version_option(package_name="stream-claude")
def main(
    prompt: str | None,
    model: str | None,
    system_prompt: str | None,
    max_budget_usd: float | None,
    allowed_tools: str | None,
    output_format: str | None,
    timeout: float | None,
    cwd: str | None,
    permission_mode: str | None,
    effort: str | None,
    no_color: bool,
    show_tools: bool,
    verbose: bool,
    no_retry: bool,
    include_partial: bool,
    resume: str | None,
    continue_conversation: bool,
    session_id: str | None,
) -> None:
    """Stream responses from Claude Code CLI.

    PROMPT is the question or instruction for Claude.
    You can also pipe input via stdin (e.g., cat file.py | stream-claude "Review this").
    """
    _setup_logging(verbose)

    # Read stdin if piped
    stdin_content = _read_stdin()

    # Combine prompt
    try:
        full_prompt = _combine_prompt(prompt, stdin_content)
    except click.UsageError as exc:
        click.echo(str(exc), err=True)
        sys.exit(1)

    # Load config
    config_mgr = ConfigManager(cwd=cwd)
    config = config_mgr.resolve(
        model=model,
        system_prompt=system_prompt,
        max_budget_usd=max_budget_usd,
        allowed_tools=[t.strip() for t in allowed_tools.split(",")] if allowed_tools else None,
        format=output_format,
        timeout_seconds=timeout,
        cwd=cwd,
        permission_mode=permission_mode,
        effort=effort,
        no_color=no_color,
        include_partial_messages=include_partial,
    )

    # Determine output format
    fmt = output_format or config.format or "text"
    use_color = not no_color and not config.no_color and sys.stdout.isatty()

    # Create client
    tools_list = config.allowed_tools
    cli_kwargs: dict[str, Any] = {
        "model": config.model,
        "system_prompt": config.system_prompt,
        "max_budget_usd": config.max_budget_usd,
        "allowed_tools": tools_list,
        "permission_mode": config.permission_mode,
        "cwd": config.cwd,
        "timeout_seconds": config.timeout_seconds,
        "effort": config.effort,
        "include_partial_messages": config.include_partial_messages,
        "retry": not no_retry,
    }
    if resume is not None:
        cli_kwargs["resume"] = resume
    if continue_conversation:
        cli_kwargs["continue_conversation"] = True
    if session_id is not None:
        cli_kwargs["session_id"] = session_id

    cli = StreamCLI(**cli_kwargs)

    # Create formatter
    formatter = OutputFormatter(
        format=fmt,
        color=use_color,
        show_tools=show_tools,
    )

    # Stream events
    try:
        if fmt == "text":
            # For text mode, use stream_text for efficiency
            for chunk in cli.stream_text(full_prompt):
                sys.stdout.write(chunk)
                sys.stdout.flush()
            # Final newline
            sys.stdout.write("\n")
            sys.stdout.flush()
        else:
            # For events and json modes, use stream with formatter
            for event in cli.stream(full_prompt):
                formatter.handle(event)

    except KeyboardInterrupt:
        click.echo("\n[Interrupted]", err=True)
        sys.exit(130)
    except click.Abort:
        click.echo("\n[Aborted]", err=True)
        sys.exit(130)
    except Exception as exc:
        click.echo(f"\nError: {exc}", err=True)
        if verbose:
            import traceback
            traceback.print_exc(file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
