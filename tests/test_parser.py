"""Tests for NDJSONParser."""

from __future__ import annotations

import json

import pytest

from stream_claude.parser import NDJSONParser


class TestParseLineHappyPath:
    """parse_line happy path tests."""

    def test_valid_json_dict_returns_dict(self):
        parser = NDJSONParser()
        result = parser.parse_line('{"type": "system", "model": "sonnet"}')
        assert result == {"type": "system", "model": "sonnet"}

    def test_nested_json_dict(self):
        parser = NDJSONParser()
        data = {"type": "assistant", "message": {"content": [{"type": "text"}]}}
        result = parser.parse_line(json.dumps(data))
        assert result == data


class TestFeedHappyPath:
    """feed happy path tests."""

    def test_single_complete_line(self):
        parser = NDJSONParser()
        result = parser.feed('{"type": "system"}\n')
        assert result == [{"type": "system"}]

    def test_multiple_lines(self):
        parser = NDJSONParser()
        chunk = '{"a": 1}\n{"b": 2}\n{"c": 3}\n'
        result = parser.feed(chunk)
        assert result == [{"a": 1}, {"b": 2}, {"c": 3}]

    def test_bytes_input_decodes_and_parses(self):
        parser = NDJSONParser()
        data = b'{"type": "system"}\n'
        result = parser.feed(data)
        assert result == [{"type": "system"}]

    def test_flush_after_incomplete_feed(self):
        parser = NDJSONParser()
        # Feed without trailing newline
        result1 = parser.feed('{"type": "system"}')
        assert result1 == []
        # Flush returns the buffered line
        result2 = parser.flush()
        assert result2 == [{"type": "system"}]

    def test_reset_clears_buffer(self):
        parser = NDJSONParser()
        parser.feed('{"partial":')
        parser.reset()
        assert parser.flush() == []


class TestParseLineEdgeCases:
    """parse_line edge case tests."""

    def test_empty_string_returns_none(self):
        parser = NDJSONParser()
        assert parser.parse_line("") is None

    def test_whitespace_only_returns_none(self):
        parser = NDJSONParser()
        assert parser.parse_line("   \t  ") is None

    def test_json_array_returns_none(self):
        parser = NDJSONParser()
        assert parser.parse_line("[1, 2, 3]") is None

    def test_json_number_returns_none(self):
        parser = NDJSONParser()
        assert parser.parse_line("42") is None

    def test_json_string_returns_none(self):
        parser = NDJSONParser()
        assert parser.parse_line('"hello"') is None


class TestFeedEdgeCases:
    """feed edge case tests."""

    def test_partial_line_across_two_chunks(self):
        parser = NDJSONParser()
        # First chunk: partial JSON
        result1 = parser.feed('{"type": ')
        assert result1 == []
        # Second chunk: completes the line
        result2 = parser.feed('"system"}\n')
        assert result2 == [{"type": "system"}]

    def test_empty_chunk_returns_empty_list(self):
        parser = NDJSONParser()
        assert parser.feed("") == []

    def test_large_json_over_10kb(self):
        parser = NDJSONParser()
        large_value = "x" * 12000
        data = {"key": large_value}
        line = json.dumps(data) + "\n"
        result = parser.feed(line)
        assert len(result) == 1
        assert result[0]["key"] == large_value

    def test_unicode_special_characters(self):
        parser = NDJSONParser()
        data = {"text": "Hello \u4e16\u754c! \ud83d\ude00 \u00e9\u00e8\u00ea"}
        line = json.dumps(data, ensure_ascii=False) + "\n"
        result = parser.feed(line)
        assert result[0]["text"] == data["text"]


class TestParseLineErrors:
    """parse_line error case tests."""

    def test_invalid_json_returns_none(self):
        parser = NDJSONParser()
        assert parser.parse_line("{invalid json}") is None

    def test_invalid_json_no_exception_raised(self):
        parser = NDJSONParser()
        # Should not raise any exception
        result = parser.parse_line("{broken: [}")
        assert result is None

    def test_feed_invalid_utf8_bytes_handles_gracefully(self):
        parser = NDJSONParser()
        # Invalid UTF-8 bytes followed by valid JSON
        bad_bytes = b'\xff\xfe{"ok": true}\n'
        result = parser.feed(bad_bytes)
        # Should handle gracefully (replacement characters) and try to parse
        # The result depends on replacement behavior; the important thing is no crash
        assert isinstance(result, list)
