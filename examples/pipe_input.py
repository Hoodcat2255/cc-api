#!/usr/bin/env python3
"""Pipe input example - reading from stdin.

Usage:
    echo "Review this code" | python examples/pipe_input.py
    cat file.py | python examples/pipe_input.py "Review this"
    python examples/pipe_input.py "What is 2+2?"

Demonstrates:
- Reading piped input from stdin when not a tty
- Combining stdin content with an optional CLI argument
- Streaming the response to stdout
- Useful for piping file contents or other data to Claude
"""

import sys

from stream_claude import (
    CLINotFoundError,
    ProcessError,
    StreamCLI,
)


def build_prompt() -> str:
    """Build a prompt from stdin and/or CLI arguments.

    If stdin has piped data, it is read and optionally combined with
    the first CLI argument as an instruction prefix. If no pipe data
    is present, the CLI argument is used directly.

    Returns:
        The assembled prompt string.
    """
    stdin_content = ""
    instruction = ""

    # Read piped stdin if available
    if not sys.stdin.isatty():
        stdin_content = sys.stdin.read().strip()

    # Read optional instruction from CLI args
    if len(sys.argv) > 1:
        instruction = " ".join(sys.argv[1:])

    if stdin_content and instruction:
        return f"{instruction}\n\n{stdin_content}"
    elif stdin_content:
        return stdin_content
    elif instruction:
        return instruction
    else:
        print(
            "Usage: echo 'text' | python examples/pipe_input.py [instruction]",
            file=sys.stderr,
        )
        print(
            "   or: python examples/pipe_input.py 'your prompt'",
            file=sys.stderr,
        )
        sys.exit(1)


def main() -> None:
    prompt = build_prompt()

    cli = StreamCLI(model="sonnet")

    try:
        for chunk in cli.stream_text(prompt):
            sys.stdout.write(chunk)
            sys.stdout.flush()
        print()  # Final newline
    except CLINotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
    except ProcessError as exc:
        print(f"Process error (exit code {exc.exit_code}): {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
