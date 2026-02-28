# CLAUDE.md

## Project Overview

cc-api (stream-claude) - Python wrapper for Claude Code CLI streaming with NDJSON parsing.

## Tech Stack

- Python 3.10+
- Click (CLI framework)
- pytest + pytest-asyncio (testing)
- setuptools (packaging)

## Project Structure

```
cc-api/
  stream_claude/     # Main package
    cli.py           # CLI entry point (Click)
    client.py        # Core streaming client
    parser.py        # NDJSON parser
    events.py        # Event types
    config.py        # Configuration
    cost.py          # Cost tracking
    errors.py        # Error types
    formatter.py     # Output formatting
    retry.py         # Retry logic
    router.py        # Event routing
    watchdog.py      # Process watchdog
  tests/             # Test suite
  examples/          # Usage examples
  docs/              # Design documents, research, blueprints
```

## Development Commands

```bash
# Install in development mode
pip install -e ".[dev]"

# Run tests
pytest

# Run specific test
pytest tests/test_parser.py -v

# Run CLI
stream-claude --help
```

## Key Design Decisions

- CLI wraps `claude` CLI subprocess with `--output-format stream-json`
- NDJSON line-by-line parsing for memory efficiency
- Async support via asyncio subprocess
- Cost tracking based on token usage from stream events
