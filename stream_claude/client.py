"""StreamCLI: Core wrapper for Claude Code CLI streaming."""

from __future__ import annotations

import asyncio
import logging
import signal
import shutil
import subprocess
import time
from collections.abc import AsyncGenerator, Generator
from typing import Any

from stream_claude.cost import CostTracker
from stream_claude.errors import CLINotFoundError, ProcessError
from stream_claude.events import DoneEvent, StreamEvent, StreamResult, SystemEvent, TextEvent
from stream_claude.parser import NDJSONParser
from stream_claude.retry import RetryPolicy
from stream_claude.router import EventRouter
from stream_claude.watchdog import ProcessWatchdog

logger = logging.getLogger(__name__)

# Default CLI binary name
_DEFAULT_CLI = "claude"


class StreamCLI:
    """Wrapper around Claude Code CLI for streaming responses.

    Executes `claude -p --output-format stream-json` as a subprocess
    and parses the NDJSON output into structured events or text chunks.

    Args:
        model: Model name (e.g., "sonnet", "opus", "claude-sonnet-4-5-20250929").
        system_prompt: System prompt to prepend.
        max_budget_usd: Maximum cost in USD.
        allowed_tools: List of allowed tool names (e.g., ["Read", "Grep"]).
        permission_mode: Permission mode ("default", "acceptEdits", "plan", "dontAsk", "bypassPermissions").
        cwd: Working directory for the CLI process.
        timeout_seconds: Total timeout in seconds (default 300).
        effort: Effort level ("low", "medium", "high").
        cli_path: Path to the claude CLI binary (default: auto-detect).
        include_partial_messages: Whether to include partial message chunks.
        no_session_persistence: Whether to disable session persistence (default True for non-interactive).
        idle_timeout: Max seconds between events before timeout (default 120).
        first_event_timeout: Max seconds to wait for first event (default 60).
        retry: Whether to enable automatic retries (default True).
        max_retries: Maximum number of API retries (default 3).
        session_budget_usd: Optional session-level budget limit in USD.
        session_id: Specific session ID to use.
        resume: Session to resume (string for session_id, True for latest).
        continue_conversation: Whether to continue the most recent conversation.
    """

    def __init__(
        self,
        *,
        model: str | None = None,
        system_prompt: str | None = None,
        max_budget_usd: float | None = None,
        allowed_tools: list[str] | None = None,
        permission_mode: str | None = None,
        cwd: str | None = None,
        timeout_seconds: float = 300,
        effort: str | None = None,
        cli_path: str | None = None,
        include_partial_messages: bool = False,
        no_session_persistence: bool = True,
        idle_timeout: float = 120,
        first_event_timeout: float = 60,
        retry: bool = True,
        max_retries: int = 3,
        session_budget_usd: float | None = None,
        session_id: str | None = None,
        resume: str | bool | None = None,
        continue_conversation: bool = False,
    ) -> None:
        self.model = model
        self.system_prompt = system_prompt
        self.max_budget_usd = max_budget_usd
        self.allowed_tools = allowed_tools
        self.permission_mode = permission_mode
        self.cwd = cwd
        self.timeout_seconds = timeout_seconds
        self.effort = effort
        self.cli_path = cli_path or _DEFAULT_CLI
        self.include_partial_messages = include_partial_messages
        self.no_session_persistence = no_session_persistence
        self.idle_timeout = idle_timeout
        self.first_event_timeout = first_event_timeout
        self.retry_enabled = retry
        self.max_retries = max_retries
        self.session_id = session_id
        self.resume = resume
        self.continue_conversation = continue_conversation
        self._cost_tracker = CostTracker(
            model=model or "sonnet",
            session_budget_usd=session_budget_usd,
        )
        self._retry_policy = RetryPolicy(
            max_process_retries=2,
            max_api_retries=max_retries,
        ) if retry else None

    def _find_cli(self) -> str:
        """Find the claude CLI binary path.

        Returns:
            Absolute path to the CLI binary.

        Raises:
            CLINotFoundError: If the CLI is not found.
        """
        path = shutil.which(self.cli_path)
        if path is None:
            raise CLINotFoundError()
        return path

    def _build_command(
        self,
        prompt: str,
        **kwargs: Any,
    ) -> list[str]:
        """Build the CLI command list.

        Args:
            prompt: The user prompt.
            **kwargs: Override options for this call.

        Returns:
            Command list suitable for subprocess.Popen.
        """
        cli = self._find_cli()
        cmd = [cli, "-p", prompt, "--output-format", "stream-json", "--verbose"]

        # Merge instance defaults with per-call overrides
        model = kwargs.get("model", self.model)
        system_prompt = kwargs.get("system_prompt", self.system_prompt)
        max_budget = kwargs.get("max_budget_usd", self.max_budget_usd)
        tools = kwargs.get("allowed_tools", self.allowed_tools)
        perm_mode = kwargs.get("permission_mode", self.permission_mode)
        effort = kwargs.get("effort", self.effort)
        include_partial = kwargs.get(
            "include_partial_messages", self.include_partial_messages
        )
        no_session = kwargs.get(
            "no_session_persistence", self.no_session_persistence
        )
        session_id = kwargs.get("session_id", self.session_id)
        resume = kwargs.get("resume", self.resume)
        continue_conversation = kwargs.get(
            "continue_conversation", self.continue_conversation
        )

        # Auto-disable no_session_persistence when resume or continue is active
        if resume or continue_conversation:
            no_session = False

        if model:
            cmd.extend(["--model", model])
        if system_prompt:
            cmd.extend(["--system-prompt", system_prompt])
        if max_budget is not None:
            cmd.extend(["--max-budget-usd", str(max_budget)])
        if tools:
            cmd.extend(["--allowedTools", ",".join(tools)])
        if perm_mode:
            cmd.extend(["--permission-mode", perm_mode])
        if effort:
            cmd.extend(["--effort", effort])
        if include_partial:
            cmd.append("--include-partial-messages")
        if session_id:
            cmd.extend(["--session-id", session_id])
        if isinstance(resume, str):
            cmd.extend(["--resume", resume])
        elif resume is True:
            cmd.append("--resume")
        if continue_conversation:
            cmd.append("--continue")
        if no_session:
            cmd.append("--no-session-persistence")

        return cmd

    def _spawn_process(
        self,
        cmd: list[str],
        cwd: str | None = None,
    ) -> subprocess.Popen[bytes]:
        """Spawn the Claude CLI subprocess.

        Args:
            cmd: Command list.
            cwd: Working directory.

        Returns:
            The running subprocess.

        Raises:
            CLINotFoundError: If the CLI binary is not found.
        """
        try:
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                stdin=subprocess.DEVNULL,
                cwd=cwd or self.cwd,
            )
        except FileNotFoundError:
            raise CLINotFoundError()
        return process

    def _read_stream(
        self,
        process: subprocess.Popen[bytes],
    ) -> Generator[dict[str, Any], None, None]:
        """Read NDJSON events from the subprocess stdout.

        Args:
            process: Running subprocess with stdout pipe.

        Yields:
            Parsed JSON dicts from each NDJSON line.
        """
        parser = NDJSONParser()
        assert process.stdout is not None

        for raw_line in process.stdout:
            for obj in parser.feed(raw_line):
                yield obj

        # Flush any remaining buffer
        for obj in parser.flush():
            yield obj

    def _classify_stderr_error(
        self,
        exit_code: int,
        stderr: str,
    ) -> ProcessError:
        """Classify a process error based on stderr content.

        Args:
            exit_code: Process exit code.
            stderr: Captured stderr text.

        Returns:
            Appropriate error instance.
        """
        from stream_claude.errors import AuthenticationError

        stderr_lower = stderr.lower()
        if "auth" in stderr_lower or "login" in stderr_lower or "unauthorized" in stderr_lower:
            return AuthenticationError(stderr)
        return ProcessError(exit_code, stderr)

    def _cleanup_process(self, process: subprocess.Popen[bytes]) -> None:
        """Clean up a subprocess, checking exit code.

        Args:
            process: The subprocess to clean up.

        Raises:
            ProcessError: If the process exited with an error.
        """
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

        exit_code = process.returncode
        if exit_code is not None and exit_code != 0:
            stderr = ""
            if process.stderr:
                try:
                    stderr = process.stderr.read().decode("utf-8", errors="replace")
                except Exception:
                    pass
            raise self._classify_stderr_error(exit_code, stderr)

    def stream(
        self,
        prompt: str,
        **kwargs: Any,
    ) -> Generator[StreamEvent, None, None]:
        """Stream structured events from Claude.

        Yields typed StreamEvent objects (TextEvent, ToolUseEvent, etc.)
        parsed from the CLI's NDJSON output. Includes timeout protection
        via ProcessWatchdog and optional cost tracking.

        Args:
            prompt: The user prompt.
            **kwargs: Override options for this call.

        Yields:
            StreamEvent subclass instances.

        Raises:
            CLINotFoundError: If Claude CLI is not installed.
            ProcessError: If the process exits with an error.
            TimeoutError: If any timeout is exceeded.
        """
        def _do_stream() -> Generator[StreamEvent, None, None]:
            cmd = self._build_command(prompt, **kwargs)
            process = self._spawn_process(cmd, kwargs.get("cwd"))
            router = EventRouter()
            self._cost_tracker.start_request(kwargs.get("model", self.model))

            watchdog = ProcessWatchdog(
                process,
                first_event_timeout=self.first_event_timeout,
                idle_timeout=self.idle_timeout,
                total_timeout=self.timeout_seconds,
            )

            try:
                for obj in self._read_stream(process):
                    watchdog.feed()
                    event = router.route(obj)
                    if event is not None:
                        # Track cost from done events
                        if isinstance(event, DoneEvent):
                            if event.cost_usd is not None:
                                self._cost_tracker.track_reported_cost(event.cost_usd)
                            if event.tokens:
                                self._cost_tracker.track_tokens(
                                    input_tokens=event.tokens.get("input", 0),
                                    output_tokens=event.tokens.get("output", 0),
                                )
                        yield event

            finally:
                watchdog.stop()
                self._cost_tracker.end_request()
                self._cleanup_process(process)

        if self._retry_policy:
            yield from self._retry_policy.execute_generator(_do_stream)
        else:
            yield from _do_stream()

    def stream_text(
        self,
        prompt: str,
        **kwargs: Any,
    ) -> Generator[str, None, None]:
        """Stream text chunks from Claude.

        This is the simplest streaming interface. It yields only the
        text content, ignoring tool use events and metadata.

        Args:
            prompt: The user prompt.
            **kwargs: Override options for this call.

        Yields:
            Text chunks as they arrive.

        Raises:
            CLINotFoundError: If Claude CLI is not installed.
            ProcessError: If the process exits with an error.
        """
        cmd = self._build_command(prompt, **kwargs)
        process = self._spawn_process(cmd, kwargs.get("cwd"))

        try:
            for obj in self._read_stream(process):
                msg_type = obj.get("type", "")

                if msg_type == "assistant":
                    # Try direct content field
                    content = obj.get("content", "")
                    if isinstance(content, str) and content:
                        yield content
                    elif isinstance(content, list):
                        for block in content:
                            if isinstance(block, dict) and block.get("type") == "text":
                                text = block.get("text", "")
                                if text:
                                    yield text
                    # Also check message.content structure
                    message = obj.get("message", {})
                    if isinstance(message, dict):
                        msg_content = message.get("content", [])
                        if isinstance(msg_content, list):
                            for block in msg_content:
                                if isinstance(block, dict) and block.get("type") == "text":
                                    text = block.get("text", "")
                                    if text:
                                        yield text

                elif msg_type == "result":
                    # The result message contains the final complete text
                    result_text = obj.get("result", "")
                    # Don't yield result text since we already streamed chunks
                    # But log cost info if available
                    cost = obj.get("total_cost_usd")
                    duration = obj.get("duration_ms")
                    if cost is not None:
                        logger.info("Cost: $%.4f", cost)
                    if duration is not None:
                        logger.info("Duration: %.1fs", duration / 1000)

        finally:
            self._cleanup_process(process)

    def ask(
        self,
        prompt: str,
        **kwargs: Any,
    ) -> StreamResult:
        """Send a prompt and wait for the complete response.

        Args:
            prompt: The user prompt.
            **kwargs: Override options for this call.

        Returns:
            StreamResult with the complete response data.

        Raises:
            CLINotFoundError: If Claude CLI is not installed.
            ProcessError: If the process exits with an error.
        """
        start_time = time.monotonic()
        router = EventRouter()
        cost_usd: float | None = None
        duration_seconds: float = 0.0
        num_turns: int = 0
        tokens: dict = {}
        model_usage: dict = {}
        session_id: str = ""

        cmd = self._build_command(prompt, **kwargs)
        process = self._spawn_process(cmd, kwargs.get("cwd"))

        try:
            for obj in self._read_stream(process):
                event = router.route(obj)
                if event is not None:
                    if isinstance(event, SystemEvent):
                        session_id = event.session_id
                    if isinstance(event, DoneEvent):
                        cost_usd = event.cost_usd
                        duration_seconds = event.duration_seconds
                        num_turns = event.num_turns
                        tokens = event.tokens
                        model_usage = event.model_usage

        finally:
            self._cleanup_process(process)

        elapsed = time.monotonic() - start_time

        return StreamResult(
            text=router.accumulated_text,
            tokens=tokens,
            cost_usd=cost_usd,
            tools_used=router.tools_seen,
            duration_seconds=duration_seconds or elapsed,
            exit_code=process.returncode,
            num_turns=num_turns,
            model_usage=model_usage,
            session_id=session_id,
        )

    @property
    def cost_tracker(self) -> CostTracker:
        """Access the cost tracker for session-level cost monitoring."""
        return self._cost_tracker

    async def astream(
        self,
        prompt: str,
        **kwargs: Any,
    ) -> AsyncGenerator[StreamEvent, None]:
        """Async stream structured events from Claude.

        Uses asyncio.create_subprocess_exec for non-blocking I/O.

        Args:
            prompt: The user prompt.
            **kwargs: Override options for this call.

        Yields:
            StreamEvent subclass instances.

        Raises:
            CLINotFoundError: If Claude CLI is not installed.
            ProcessError: If the process exits with an error.
        """
        from stream_claude.parser import NDJSONParser

        cmd = self._build_command(prompt, **kwargs)
        cwd = kwargs.get("cwd", self.cwd)
        router = EventRouter()
        parser = NDJSONParser()
        self._cost_tracker.start_request(kwargs.get("model", self.model))

        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                stdin=asyncio.subprocess.DEVNULL,
                cwd=cwd,
            )
        except FileNotFoundError:
            raise CLINotFoundError()

        try:
            assert process.stdout is not None

            async for raw_line in process.stdout:
                for obj in parser.feed(raw_line):
                    event = router.route(obj)
                    if event is not None:
                        if isinstance(event, DoneEvent):
                            if event.cost_usd is not None:
                                self._cost_tracker.track_reported_cost(event.cost_usd)
                            if event.tokens:
                                self._cost_tracker.track_tokens(
                                    input_tokens=event.tokens.get("input", 0),
                                    output_tokens=event.tokens.get("output", 0),
                                )
                        yield event

            # Flush remaining buffer
            for obj in parser.flush():
                event = router.route(obj)
                if event is not None:
                    yield event

        finally:
            self._cost_tracker.end_request()

            # Cleanup async process
            if process.returncode is None:
                try:
                    process.terminate()
                    await asyncio.wait_for(process.wait(), timeout=5)
                except asyncio.TimeoutError:
                    process.kill()
                    await process.wait()

            exit_code = process.returncode
            if exit_code is not None and exit_code != 0:
                stderr = ""
                if process.stderr:
                    stderr_bytes = await process.stderr.read()
                    stderr = stderr_bytes.decode("utf-8", errors="replace")
                raise self._classify_stderr_error(exit_code, stderr)

    async def astream_text(
        self,
        prompt: str,
        **kwargs: Any,
    ) -> AsyncGenerator[str, None]:
        """Async stream text chunks from Claude.

        Convenience method that yields only text content.

        Args:
            prompt: The user prompt.
            **kwargs: Override options for this call.

        Yields:
            Text chunks as they arrive.
        """
        async for event in self.astream(prompt, **kwargs):
            if isinstance(event, TextEvent):
                yield event.text
