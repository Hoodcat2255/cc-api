"""Cost tracking for Claude API usage."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

# Model pricing in USD per million tokens (2026-02 pricing)
PRICING: dict[str, dict[str, float]] = {
    # Opus
    "claude-opus-4-6": {"input": 15.0, "output": 75.0},
    "claude-opus-4-5-20250514": {"input": 15.0, "output": 75.0},
    # Sonnet
    "claude-sonnet-4-5-20250929": {"input": 3.0, "output": 15.0},
    "claude-sonnet-4-5-20250514": {"input": 3.0, "output": 15.0},
    # Haiku
    "claude-3-5-haiku-latest": {"input": 0.80, "output": 4.0},
    "claude-3-5-haiku-20241022": {"input": 0.80, "output": 4.0},
    # Aliases
    "opus": {"input": 15.0, "output": 75.0},
    "sonnet": {"input": 3.0, "output": 15.0},
    "haiku": {"input": 0.80, "output": 4.0},
}


@dataclass
class UsageRecord:
    """Record of token usage for a single request."""
    input_tokens: int = 0
    output_tokens: int = 0
    model: str = ""
    cost_usd: float | None = None  # Reported cost from CLI
    estimated_cost_usd: float = 0.0  # Our estimate

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


@dataclass
class SessionUsage:
    """Aggregated usage across a session."""
    records: list[UsageRecord] = field(default_factory=list)
    budget_usd: float | None = None

    @property
    def total_cost_usd(self) -> float:
        """Total cost across all records (using reported if available, else estimated)."""
        total = 0.0
        for r in self.records:
            if r.cost_usd is not None:
                total += r.cost_usd
            else:
                total += r.estimated_cost_usd
        return total

    @property
    def total_input_tokens(self) -> int:
        return sum(r.input_tokens for r in self.records)

    @property
    def total_output_tokens(self) -> int:
        return sum(r.output_tokens for r in self.records)

    @property
    def budget_remaining(self) -> float | None:
        if self.budget_usd is None:
            return None
        return self.budget_usd - self.total_cost_usd

    @property
    def is_over_budget(self) -> bool:
        if self.budget_usd is None:
            return False
        return self.total_cost_usd >= self.budget_usd


class CostTracker:
    """Track costs across streaming events and sessions.

    Args:
        model: Default model name for cost estimation.
        session_budget_usd: Optional session-level budget limit.
    """

    def __init__(
        self,
        *,
        model: str = "sonnet",
        session_budget_usd: float | None = None,
    ) -> None:
        self._model = model
        self._session = SessionUsage(budget_usd=session_budget_usd)
        self._current: UsageRecord | None = None

    def start_request(self, model: str | None = None) -> None:
        """Start tracking a new request.

        Args:
            model: Model name (overrides default).
        """
        self._current = UsageRecord(model=model or self._model)

    def track_tokens(
        self,
        input_tokens: int = 0,
        output_tokens: int = 0,
    ) -> None:
        """Update token counts for the current request.

        Args:
            input_tokens: Number of input tokens.
            output_tokens: Number of output tokens.
        """
        if self._current is None:
            self.start_request()
        assert self._current is not None

        self._current.input_tokens += input_tokens
        self._current.output_tokens += output_tokens
        self._current.estimated_cost_usd = self._estimate_cost(
            self._current.input_tokens,
            self._current.output_tokens,
            self._current.model,
        )

    def track_reported_cost(self, cost_usd: float) -> None:
        """Record the cost reported by the CLI.

        Args:
            cost_usd: Cost in USD as reported by Claude CLI.
        """
        if self._current is None:
            self.start_request()
        assert self._current is not None

        self._current.cost_usd = cost_usd

    def end_request(self) -> UsageRecord | None:
        """End the current request and add to session.

        Returns:
            The completed UsageRecord, or None if no request was active.
        """
        if self._current is None:
            return None

        record = self._current
        self._session.records.append(record)
        self._current = None

        logger.info(
            "Request cost: $%.4f (tokens: %d in / %d out, model: %s)",
            record.cost_usd if record.cost_usd is not None else record.estimated_cost_usd,
            record.input_tokens,
            record.output_tokens,
            record.model,
        )

        return record

    @property
    def session(self) -> SessionUsage:
        """Get the current session usage."""
        return self._session

    @property
    def current_request(self) -> UsageRecord | None:
        """Get the current request record."""
        return self._current

    def _estimate_cost(
        self,
        input_tokens: int,
        output_tokens: int,
        model: str,
    ) -> float:
        """Estimate cost based on token counts and model pricing.

        Args:
            input_tokens: Number of input tokens.
            output_tokens: Number of output tokens.
            model: Model name.

        Returns:
            Estimated cost in USD.
        """
        pricing = PRICING.get(model)
        if pricing is None:
            # Try to match partial model name
            for key, price in PRICING.items():
                if key in model or model in key:
                    pricing = price
                    break

        if pricing is None:
            # Default to sonnet pricing
            pricing = PRICING["sonnet"]
            logger.debug("Unknown model '%s', using sonnet pricing", model)

        input_cost = (input_tokens / 1_000_000) * pricing["input"]
        output_cost = (output_tokens / 1_000_000) * pricing["output"]
        return input_cost + output_cost
