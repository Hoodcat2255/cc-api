"""NDJSON stream parser with line buffering."""

from __future__ import annotations

import json
import logging
from typing import Any

logger = logging.getLogger(__name__)


class NDJSONParser:
    """Parse NDJSON (newline-delimited JSON) from a byte stream.

    Handles incomplete lines by buffering partial data until
    a complete line (terminated by newline) is received.
    """

    def __init__(self) -> None:
        self._buffer: str = ""

    def parse_line(self, line: str) -> dict[str, Any] | None:
        """Parse a single JSON line.

        Args:
            line: A string that should contain a single JSON object.

        Returns:
            Parsed dict if valid JSON, None if empty or invalid.
        """
        stripped = line.strip()
        if not stripped:
            return None
        try:
            obj = json.loads(stripped)
            if isinstance(obj, dict):
                return obj
            logger.warning("NDJSON line is not a dict: %s", type(obj).__name__)
            return None
        except json.JSONDecodeError as exc:
            logger.warning("Failed to parse NDJSON line: %s (line: %.200s)", exc, stripped)
            return None

    def feed(self, chunk: bytes | str) -> list[dict[str, Any]]:
        """Feed a chunk of data and return all complete parsed objects.

        Incomplete lines are buffered until the next chunk completes them.

        Args:
            chunk: Raw bytes or string data from the stream.

        Returns:
            List of parsed JSON dicts from complete lines.
        """
        if isinstance(chunk, bytes):
            text = chunk.decode("utf-8", errors="replace")
        else:
            text = chunk

        self._buffer += text
        results: list[dict[str, Any]] = []

        # Split on newlines; last element may be incomplete
        lines = self._buffer.split("\n")
        # Keep the last (potentially incomplete) segment in buffer
        self._buffer = lines[-1]

        for line in lines[:-1]:
            parsed = self.parse_line(line)
            if parsed is not None:
                results.append(parsed)

        return results

    def flush(self) -> list[dict[str, Any]]:
        """Flush any remaining buffered data.

        Call this when the stream ends to process any final
        incomplete line.

        Returns:
            List of parsed JSON dicts (0 or 1 items).
        """
        results: list[dict[str, Any]] = []
        if self._buffer.strip():
            parsed = self.parse_line(self._buffer)
            if parsed is not None:
                results.append(parsed)
        self._buffer = ""
        return results

    def reset(self) -> None:
        """Clear the internal buffer."""
        self._buffer = ""
