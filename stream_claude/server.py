"""FastAPI server for stream-claude HTTP API."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncGenerator
from typing import Any

import uvicorn
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from stream_claude import __version__
from stream_claude.client import StreamCLI
from stream_claude.errors import CLINotFoundError, StreamError
from stream_claude.events import (
    DoneEvent,
    ErrorEvent,
    SystemEvent,
    TextEvent,
    ToolResultEvent,
    ToolUseEvent,
)

logger = logging.getLogger(__name__)

app = FastAPI(
    title="stream-claude",
    description="HTTP API for Claude Code CLI streaming",
    version=__version__,
)


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------

class PromptRequest(BaseModel):
    """Request body for /ask and /stream endpoints."""
    prompt: str = Field(..., min_length=1)
    model: str | None = None
    system_prompt: str | None = None
    max_budget_usd: float | None = None
    session_id: str | None = None
    resume: str | None = None
    continue_conversation: bool = False


class AskResponse(BaseModel):
    """Response body for POST /ask."""
    text: str
    tokens: dict[str, Any] = {}
    cost_usd: float | None = None
    tools_used: list[str] = []
    duration_seconds: float = 0.0
    num_turns: int = 0
    session_id: str = ""


class ErrorResponse(BaseModel):
    """Error response body."""
    error: str
    detail: str | None = None


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/health")
async def health() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "ok", "version": __version__}


@app.post(
    "/ask",
    response_model=AskResponse,
    responses={500: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
)
async def ask(request: PromptRequest) -> Any:
    """Send a prompt and get a complete response."""
    cli_kwargs: dict[str, Any] = {}
    if request.model is not None:
        cli_kwargs["model"] = request.model
    if request.system_prompt is not None:
        cli_kwargs["system_prompt"] = request.system_prompt
    if request.max_budget_usd is not None:
        cli_kwargs["max_budget_usd"] = request.max_budget_usd
    if request.session_id is not None:
        cli_kwargs["session_id"] = request.session_id
    if request.resume is not None:
        cli_kwargs["resume"] = request.resume
    if request.continue_conversation:
        cli_kwargs["continue_conversation"] = request.continue_conversation

    try:
        cli = StreamCLI(**cli_kwargs)
        result = cli.ask(request.prompt)
    except CLINotFoundError as exc:
        from fastapi.responses import JSONResponse
        return JSONResponse(
            status_code=503,
            content={"error": str(exc), "detail": exc.details},
        )
    except StreamError as exc:
        from fastapi.responses import JSONResponse
        return JSONResponse(
            status_code=500,
            content={"error": str(exc), "detail": exc.details},
        )

    return AskResponse(
        text=result.text,
        tokens=result.tokens,
        cost_usd=result.cost_usd,
        tools_used=result.tools_used,
        duration_seconds=result.duration_seconds,
        num_turns=result.num_turns,
        session_id=result.session_id,
    )


@app.post("/stream")
async def stream(request: PromptRequest) -> StreamingResponse:
    """Stream events via Server-Sent Events (SSE)."""
    cli_kwargs: dict[str, Any] = {}
    if request.model is not None:
        cli_kwargs["model"] = request.model
    if request.system_prompt is not None:
        cli_kwargs["system_prompt"] = request.system_prompt
    if request.max_budget_usd is not None:
        cli_kwargs["max_budget_usd"] = request.max_budget_usd
    if request.session_id is not None:
        cli_kwargs["session_id"] = request.session_id
    if request.resume is not None:
        cli_kwargs["resume"] = request.resume
    if request.continue_conversation:
        cli_kwargs["continue_conversation"] = request.continue_conversation

    cli = StreamCLI(**cli_kwargs)

    async def event_generator() -> AsyncGenerator[str, None]:
        """Generate SSE-formatted events from the CLI stream."""
        try:
            for event in cli.stream(request.prompt):
                if isinstance(event, TextEvent):
                    data = json.dumps({"text": event.text})
                    yield f"event: text\ndata: {data}\n\n"

                elif isinstance(event, DoneEvent):
                    data = json.dumps({
                        "text": event.text,
                        "tokens": event.tokens,
                        "cost_usd": event.cost_usd,
                        "duration_seconds": event.duration_seconds,
                        "num_turns": event.num_turns,
                    })
                    yield f"event: done\ndata: {data}\n\n"

                elif isinstance(event, ErrorEvent):
                    data = json.dumps({
                        "message": event.message,
                        "code": event.code,
                    })
                    yield f"event: error\ndata: {data}\n\n"

                elif isinstance(event, SystemEvent):
                    data = json.dumps({
                        "session_id": event.session_id,
                        "model": event.model,
                    })
                    yield f"event: system\ndata: {data}\n\n"

        except StreamError as exc:
            data = json.dumps({"message": str(exc), "code": None})
            yield f"event: error\ndata: {data}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    """Run the FastAPI server with uvicorn."""
    uvicorn.run(app, host="0.0.0.0", port=8000)


if __name__ == "__main__":
    main()
