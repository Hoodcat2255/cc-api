#!/usr/bin/env python3
"""Basic text streaming example.

Usage:
    python examples/basic_stream.py

Demonstrates:
- Creating a StreamCLI instance with basic options
- Using stream_text() to get text chunks in real time
- Using ask() for a complete response
- Inspecting StreamResult for tokens, cost, and duration
- Error handling for common failure cases
"""

import sys

from stream_claude import (
    CLINotFoundError,
    ProcessError,
    StreamCLI,
)


def stream_example() -> None:
    """Stream text chunks and print them as they arrive."""
    cli = StreamCLI(model="sonnet")

    prompt = "Explain what a Python generator is in 3 sentences."

    print(f"Prompt: {prompt}")
    print("-" * 40)

    for chunk in cli.stream_text(prompt):
        sys.stdout.write(chunk)
        sys.stdout.flush()

    print()  # Newline after streaming completes


def ask_example() -> None:
    """Use ask() to get a complete response with metadata."""
    cli = StreamCLI(model="sonnet")

    prompt = "What is the capital of France? Answer in one sentence."

    print(f"\nPrompt: {prompt}")
    print("-" * 40)

    result = cli.ask(prompt)

    print(f"Response: {result.text}")
    print(f"Tokens:   {result.tokens}")
    print(f"Cost:     ${result.cost_usd:.4f}" if result.cost_usd else "Cost:     N/A")
    print(f"Duration: {result.duration_seconds:.1f}s")
    print(f"Turns:    {result.num_turns}")


def main() -> None:
    try:
        stream_example()
        ask_example()
    except CLINotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        print(
            "Install Claude Code CLI: npm install -g @anthropic-ai/claude-code",
            file=sys.stderr,
        )
        sys.exit(1)
    except ProcessError as exc:
        print(f"Process error (exit code {exc.exit_code}): {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
