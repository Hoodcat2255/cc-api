#!/usr/bin/env python3
"""Async streaming example.

Usage:
    python examples/async_stream.py

Demonstrates:
- Using astream() to get async events with full type information
- Handling TextEvent, ToolUseEvent, and DoneEvent separately
- Using astream_text() for simple async text streaming
- Running async code with asyncio.run()
"""

import asyncio
import sys

from stream_claude import (
    CLINotFoundError,
    DoneEvent,
    ProcessError,
    StreamCLI,
    TextEvent,
    ToolUseEvent,
)


async def structured_stream() -> None:
    """Stream events and handle each type differently."""
    cli = StreamCLI(model="sonnet")

    prompt = "What are 3 interesting facts about octopuses?"

    print(f"Prompt: {prompt}")
    print("-" * 40)

    async for event in cli.astream(prompt):
        if isinstance(event, TextEvent):
            sys.stdout.write(event.text)
            sys.stdout.flush()

        elif isinstance(event, ToolUseEvent):
            print(f"\n[Tool: {event.tool_name}]")

        elif isinstance(event, DoneEvent):
            print()  # Newline after text
            if event.cost_usd is not None:
                print(f"Cost: ${event.cost_usd:.4f}")
            if event.tokens:
                print(
                    f"Tokens: {event.tokens.get('input', 0)} in"
                    f" / {event.tokens.get('output', 0)} out"
                )


async def simple_text_stream() -> None:
    """Stream only text chunks using the convenience method."""
    cli = StreamCLI(model="sonnet")

    prompt = "Write a haiku about programming."

    print(f"\nPrompt: {prompt}")
    print("-" * 40)

    async for chunk in cli.astream_text(prompt):
        sys.stdout.write(chunk)
        sys.stdout.flush()

    print()


async def main() -> None:
    try:
        await structured_stream()
        await simple_text_stream()
    except CLINotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
    except ProcessError as exc:
        print(f"Process error (exit code {exc.exit_code}): {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
