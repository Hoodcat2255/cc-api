"""Tests for the FastAPI server (stream_claude.server)."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import AsyncClient, ASGITransport

from stream_claude.events import (
    DoneEvent,
    ErrorEvent,
    StreamResult,
    SystemEvent,
    TextEvent,
    ToolUseEvent,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def sample_stream_result() -> StreamResult:
    """A complete StreamResult as returned by StreamCLI.ask()."""
    return StreamResult(
        text="Hello, world!",
        tokens={"input": 100, "output": 50},
        cost_usd=0.0042,
        tools_used=[],
        duration_seconds=1.5,
        exit_code=0,
        num_turns=1,
        model_usage={},
    )


@pytest.fixture
def sample_stream_events() -> list:
    """A sequence of StreamEvent objects for streaming tests."""
    return [
        SystemEvent(type="system", session_id="sess-123", model="sonnet"),
        TextEvent(type="text", text="Hello", snapshot="Hello"),
        TextEvent(type="text", text=", world!", snapshot="Hello, world!"),
        DoneEvent(
            type="done",
            text="Hello, world!",
            tokens={"input": 100, "output": 50},
            cost_usd=0.0042,
            duration_seconds=1.5,
            num_turns=1,
        ),
    ]


# ---------------------------------------------------------------------------
# GET /health
# ---------------------------------------------------------------------------

class TestHealthEndpoint:
    """Tests for GET /health endpoint."""

    @pytest.mark.asyncio
    async def test_health_returns_200(self):
        """Health endpoint should return 200 OK."""
        from stream_claude.server import app

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.get("/health")
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_health_returns_status_ok(self):
        """Health endpoint should return {"status": "ok"} in response body."""
        from stream_claude.server import app

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.get("/health")
        data = response.json()
        assert data["status"] == "ok"

    @pytest.mark.asyncio
    async def test_health_returns_version(self):
        """Health endpoint should include the package version."""
        from stream_claude.server import app

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.get("/health")
        data = response.json()
        assert "version" in data


# ---------------------------------------------------------------------------
# POST /ask
# ---------------------------------------------------------------------------

class TestAskEndpoint:
    """Tests for POST /ask endpoint."""

    @pytest.mark.asyncio
    async def test_ask_returns_200_with_valid_prompt(self, sample_stream_result):
        """POST /ask with a valid prompt should return 200."""
        from stream_claude.server import app

        with patch("stream_claude.server.StreamCLI") as MockCLI:
            instance = MockCLI.return_value
            instance.ask.return_value = sample_stream_result

            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.post(
                    "/ask", json={"prompt": "Say hello"}
                )

        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_ask_returns_response_text(self, sample_stream_result):
        """POST /ask should return the text from StreamResult."""
        from stream_claude.server import app

        with patch("stream_claude.server.StreamCLI") as MockCLI:
            instance = MockCLI.return_value
            instance.ask.return_value = sample_stream_result

            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.post(
                    "/ask", json={"prompt": "Say hello"}
                )

        data = response.json()
        assert data["text"] == "Hello, world!"

    @pytest.mark.asyncio
    async def test_ask_returns_cost_and_tokens(self, sample_stream_result):
        """POST /ask response should include cost and token usage."""
        from stream_claude.server import app

        with patch("stream_claude.server.StreamCLI") as MockCLI:
            instance = MockCLI.return_value
            instance.ask.return_value = sample_stream_result

            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.post(
                    "/ask", json={"prompt": "Say hello"}
                )

        data = response.json()
        assert data["cost_usd"] == 0.0042
        assert data["tokens"]["input"] == 100
        assert data["tokens"]["output"] == 50

    @pytest.mark.asyncio
    async def test_ask_passes_model_parameter(self, sample_stream_result):
        """POST /ask should forward optional model parameter to StreamCLI."""
        from stream_claude.server import app

        with patch("stream_claude.server.StreamCLI") as MockCLI:
            instance = MockCLI.return_value
            instance.ask.return_value = sample_stream_result

            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.post(
                    "/ask",
                    json={"prompt": "Say hello", "model": "opus"},
                )

        # StreamCLI should have been constructed with model="opus"
        MockCLI.assert_called_once()
        call_kwargs = MockCLI.call_args[1]
        assert call_kwargs["model"] == "opus"

    @pytest.mark.asyncio
    async def test_ask_passes_system_prompt(self, sample_stream_result):
        """POST /ask should forward optional system_prompt parameter."""
        from stream_claude.server import app

        with patch("stream_claude.server.StreamCLI") as MockCLI:
            instance = MockCLI.return_value
            instance.ask.return_value = sample_stream_result

            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.post(
                    "/ask",
                    json={
                        "prompt": "Say hello",
                        "system_prompt": "You are a helpful assistant",
                    },
                )

        MockCLI.assert_called_once()
        call_kwargs = MockCLI.call_args[1]
        assert call_kwargs["system_prompt"] == "You are a helpful assistant"

    @pytest.mark.asyncio
    async def test_ask_returns_422_without_prompt(self):
        """POST /ask without a prompt should return 422 validation error."""
        from stream_claude.server import app

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.post("/ask", json={})

        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_ask_returns_422_with_empty_prompt(self):
        """POST /ask with an empty string prompt should return 422."""
        from stream_claude.server import app

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.post("/ask", json={"prompt": ""})

        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_ask_handles_stream_error(self):
        """POST /ask should return 500 when StreamCLI raises StreamError."""
        from stream_claude.errors import StreamError
        from stream_claude.server import app

        with patch("stream_claude.server.StreamCLI") as MockCLI:
            instance = MockCLI.return_value
            instance.ask.side_effect = StreamError("Something went wrong")

            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.post(
                    "/ask", json={"prompt": "Say hello"}
                )

        assert response.status_code == 500
        data = response.json()
        assert "error" in data

    @pytest.mark.asyncio
    async def test_ask_handles_cli_not_found(self):
        """POST /ask should return 503 when CLI is not installed."""
        from stream_claude.errors import CLINotFoundError
        from stream_claude.server import app

        with patch("stream_claude.server.StreamCLI") as MockCLI:
            instance = MockCLI.return_value
            instance.ask.side_effect = CLINotFoundError()

            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.post(
                    "/ask", json={"prompt": "Say hello"}
                )

        assert response.status_code == 503

    @pytest.mark.asyncio
    async def test_ask_passes_max_budget(self, sample_stream_result):
        """POST /ask should forward max_budget_usd to StreamCLI."""
        from stream_claude.server import app

        with patch("stream_claude.server.StreamCLI") as MockCLI:
            instance = MockCLI.return_value
            instance.ask.return_value = sample_stream_result

            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.post(
                    "/ask",
                    json={"prompt": "Say hello", "max_budget_usd": 0.50},
                )

        MockCLI.assert_called_once()
        call_kwargs = MockCLI.call_args[1]
        assert call_kwargs["max_budget_usd"] == 0.50


# ---------------------------------------------------------------------------
# POST /stream (SSE)
# ---------------------------------------------------------------------------

class TestStreamEndpoint:
    """Tests for POST /stream SSE endpoint."""

    @pytest.mark.asyncio
    async def test_stream_returns_200(self, sample_stream_events):
        """POST /stream should return 200 with text/event-stream content type."""
        from stream_claude.server import app

        with patch("stream_claude.server.StreamCLI") as MockCLI:
            instance = MockCLI.return_value
            instance.stream.return_value = iter(sample_stream_events)

            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.post(
                    "/stream", json={"prompt": "Say hello"}
                )

        assert response.status_code == 200
        assert "text/event-stream" in response.headers["content-type"]

    @pytest.mark.asyncio
    async def test_stream_emits_text_events(self, sample_stream_events):
        """POST /stream should emit SSE events with text data."""
        from stream_claude.server import app

        with patch("stream_claude.server.StreamCLI") as MockCLI:
            instance = MockCLI.return_value
            instance.stream.return_value = iter(sample_stream_events)

            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.post(
                    "/stream", json={"prompt": "Say hello"}
                )

        # Parse SSE events from response body
        body = response.text
        events = _parse_sse_events(body)

        # Should have text events
        text_events = [e for e in events if e.get("event") == "text"]
        assert len(text_events) >= 1

    @pytest.mark.asyncio
    async def test_stream_emits_done_event(self, sample_stream_events):
        """POST /stream should emit a 'done' SSE event at the end."""
        from stream_claude.server import app

        with patch("stream_claude.server.StreamCLI") as MockCLI:
            instance = MockCLI.return_value
            instance.stream.return_value = iter(sample_stream_events)

            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.post(
                    "/stream", json={"prompt": "Say hello"}
                )

        body = response.text
        events = _parse_sse_events(body)
        done_events = [e for e in events if e.get("event") == "done"]
        assert len(done_events) == 1

    @pytest.mark.asyncio
    async def test_stream_done_event_contains_cost(self, sample_stream_events):
        """The 'done' SSE event should contain cost and token information."""
        from stream_claude.server import app

        with patch("stream_claude.server.StreamCLI") as MockCLI:
            instance = MockCLI.return_value
            instance.stream.return_value = iter(sample_stream_events)

            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.post(
                    "/stream", json={"prompt": "Say hello"}
                )

        body = response.text
        events = _parse_sse_events(body)
        done_events = [e for e in events if e.get("event") == "done"]
        assert len(done_events) == 1

        done_data = json.loads(done_events[0]["data"])
        assert "cost_usd" in done_data
        assert "tokens" in done_data

    @pytest.mark.asyncio
    async def test_stream_returns_422_without_prompt(self):
        """POST /stream without a prompt should return 422."""
        from stream_claude.server import app

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.post("/stream", json={})

        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_stream_handles_error_event(self):
        """POST /stream should emit error SSE event when stream has ErrorEvent."""
        from stream_claude.server import app

        error_events = [
            SystemEvent(type="system", session_id="s", model="sonnet"),
            ErrorEvent(type="error", message="Rate limit exceeded", code="rate_limit"),
        ]

        with patch("stream_claude.server.StreamCLI") as MockCLI:
            instance = MockCLI.return_value
            instance.stream.return_value = iter(error_events)

            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.post(
                    "/stream", json={"prompt": "Say hello"}
                )

        body = response.text
        events = _parse_sse_events(body)
        error_sse = [e for e in events if e.get("event") == "error"]
        assert len(error_sse) >= 1

    @pytest.mark.asyncio
    async def test_stream_passes_model_parameter(self, sample_stream_events):
        """POST /stream should forward optional model to StreamCLI."""
        from stream_claude.server import app

        with patch("stream_claude.server.StreamCLI") as MockCLI:
            instance = MockCLI.return_value
            instance.stream.return_value = iter(sample_stream_events)

            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.post(
                    "/stream",
                    json={"prompt": "Say hello", "model": "opus"},
                )

        MockCLI.assert_called_once()
        call_kwargs = MockCLI.call_args[1]
        assert call_kwargs["model"] == "opus"

    @pytest.mark.asyncio
    async def test_stream_text_events_have_correct_data(self, sample_stream_events):
        """Each text SSE event should contain the text chunk as JSON."""
        from stream_claude.server import app

        with patch("stream_claude.server.StreamCLI") as MockCLI:
            instance = MockCLI.return_value
            instance.stream.return_value = iter(sample_stream_events)

            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.post(
                    "/stream", json={"prompt": "Say hello"}
                )

        body = response.text
        events = _parse_sse_events(body)
        text_events = [e for e in events if e.get("event") == "text"]

        # Each text event data should be valid JSON with "text" field
        for te in text_events:
            data = json.loads(te["data"])
            assert "text" in data



# ---------------------------------------------------------------------------
# Session parameters (TDD RED phase - these should FAIL)
# ---------------------------------------------------------------------------

class TestSessionParameters:
    """Tests for session_id, resume, and continue_conversation parameters."""

    @pytest.mark.asyncio
    async def test_ask_passes_session_id(self, sample_stream_result):
        """POST /ask with session_id should forward it to StreamCLI."""
        from stream_claude.server import app

        with patch("stream_claude.server.StreamCLI") as MockCLI:
            instance = MockCLI.return_value
            instance.ask.return_value = sample_stream_result

            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.post(
                    "/ask",
                    json={"prompt": "Hello", "session_id": "sess-abc"},
                )

        MockCLI.assert_called_once()
        call_kwargs = MockCLI.call_args[1]
        assert call_kwargs["session_id"] == "sess-abc"

    @pytest.mark.asyncio
    async def test_ask_passes_resume(self, sample_stream_result):
        """POST /ask with resume should forward it to StreamCLI."""
        from stream_claude.server import app

        with patch("stream_claude.server.StreamCLI") as MockCLI:
            instance = MockCLI.return_value
            instance.ask.return_value = sample_stream_result

            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.post(
                    "/ask",
                    json={"prompt": "Hello", "resume": "sess-xyz"},
                )

        MockCLI.assert_called_once()
        call_kwargs = MockCLI.call_args[1]
        assert call_kwargs["resume"] == "sess-xyz"

    @pytest.mark.asyncio
    async def test_ask_passes_continue_conversation(self, sample_stream_result):
        """POST /ask with continue_conversation should forward it to StreamCLI."""
        from stream_claude.server import app

        with patch("stream_claude.server.StreamCLI") as MockCLI:
            instance = MockCLI.return_value
            instance.ask.return_value = sample_stream_result

            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.post(
                    "/ask",
                    json={"prompt": "Hello", "continue_conversation": True},
                )

        MockCLI.assert_called_once()
        call_kwargs = MockCLI.call_args[1]
        assert call_kwargs["continue_conversation"] is True

    @pytest.mark.asyncio
    async def test_stream_passes_session_id(self, sample_stream_events):
        """POST /stream with session_id should forward it to StreamCLI."""
        from stream_claude.server import app

        with patch("stream_claude.server.StreamCLI") as MockCLI:
            instance = MockCLI.return_value
            instance.stream.return_value = iter(sample_stream_events)

            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.post(
                    "/stream",
                    json={"prompt": "Hello", "session_id": "sess-abc"},
                )

        MockCLI.assert_called_once()
        call_kwargs = MockCLI.call_args[1]
        assert call_kwargs["session_id"] == "sess-abc"

    @pytest.mark.asyncio
    async def test_stream_passes_resume(self, sample_stream_events):
        """POST /stream with resume should forward it to StreamCLI."""
        from stream_claude.server import app

        with patch("stream_claude.server.StreamCLI") as MockCLI:
            instance = MockCLI.return_value
            instance.stream.return_value = iter(sample_stream_events)

            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.post(
                    "/stream",
                    json={"prompt": "Hello", "resume": "sess-xyz"},
                )

        MockCLI.assert_called_once()
        call_kwargs = MockCLI.call_args[1]
        assert call_kwargs["resume"] == "sess-xyz"

    @pytest.mark.asyncio
    async def test_stream_passes_continue_conversation(self, sample_stream_events):
        """POST /stream with continue_conversation should forward it to StreamCLI."""
        from stream_claude.server import app

        with patch("stream_claude.server.StreamCLI") as MockCLI:
            instance = MockCLI.return_value
            instance.stream.return_value = iter(sample_stream_events)

            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.post(
                    "/stream",
                    json={"prompt": "Hello", "continue_conversation": True},
                )

        MockCLI.assert_called_once()
        call_kwargs = MockCLI.call_args[1]
        assert call_kwargs["continue_conversation"] is True

    @pytest.mark.asyncio
    async def test_ask_response_includes_session_id(self):
        """POST /ask response should include session_id from StreamResult."""
        from stream_claude.server import app

        result_with_session = StreamResult(
            text="Hello!",
            tokens={"input": 50, "output": 20},
            cost_usd=0.001,
            tools_used=[],
            duration_seconds=0.5,
            exit_code=0,
            num_turns=1,
            model_usage={},
            session_id="sess-123",
        )

        with patch("stream_claude.server.StreamCLI") as MockCLI:
            instance = MockCLI.return_value
            instance.ask.return_value = result_with_session

            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.post(
                    "/ask", json={"prompt": "Hello"}
                )

        assert response.status_code == 200
        data = response.json()
        assert data["session_id"] == "sess-123"


# ---------------------------------------------------------------------------
# SSE parsing helper
# ---------------------------------------------------------------------------

def _parse_sse_events(body: str) -> list[dict[str, str]]:
    """Parse SSE formatted text into a list of event dicts.

    Each dict has keys: "event" (event type), "data" (data payload).
    """
    events = []
    current: dict[str, str] = {}

    for line in body.split("\n"):
        line = line.strip()

        if line.startswith("event:"):
            current["event"] = line[len("event:"):].strip()
        elif line.startswith("data:"):
            current["data"] = line[len("data:"):].strip()
        elif line == "" and current:
            events.append(current)
            current = {}

    # Don't forget the last event if body doesn't end with double newline
    if current:
        events.append(current)

    return events
