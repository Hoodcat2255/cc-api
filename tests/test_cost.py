"""Tests for CostTracker."""

from __future__ import annotations

from stream_claude.cost import CostTracker, PRICING, SessionUsage, UsageRecord


class TestCostTrackerHappyPath:
    """CostTracker happy path tests."""

    def test_start_request_initializes_record(self):
        tracker = CostTracker(model="sonnet")
        tracker.start_request()
        assert tracker.current_request is not None
        assert tracker.current_request.model == "sonnet"

    def test_start_request_with_model_override(self):
        tracker = CostTracker(model="sonnet")
        tracker.start_request(model="opus")
        assert tracker.current_request is not None
        assert tracker.current_request.model == "opus"

    def test_track_tokens_updates_current_request(self):
        tracker = CostTracker(model="sonnet")
        tracker.start_request()
        tracker.track_tokens(input_tokens=1000, output_tokens=200)
        assert tracker.current_request.input_tokens == 1000
        assert tracker.current_request.output_tokens == 200
        assert tracker.current_request.estimated_cost_usd > 0

    def test_track_reported_cost(self):
        tracker = CostTracker(model="sonnet")
        tracker.start_request()
        tracker.track_reported_cost(0.0123)
        assert tracker.current_request.cost_usd == 0.0123

    def test_end_request_adds_record_to_session(self):
        tracker = CostTracker(model="sonnet")
        tracker.start_request()
        tracker.track_tokens(input_tokens=1000, output_tokens=200)
        tracker.track_reported_cost(0.01)
        record = tracker.end_request()
        assert record is not None
        assert record.input_tokens == 1000
        assert record.cost_usd == 0.01
        assert len(tracker.session.records) == 1
        assert tracker.current_request is None

    def test_session_total_cost_usd(self):
        tracker = CostTracker(model="sonnet")
        # First request
        tracker.start_request()
        tracker.track_reported_cost(0.01)
        tracker.end_request()
        # Second request
        tracker.start_request()
        tracker.track_reported_cost(0.02)
        tracker.end_request()
        assert tracker.session.total_cost_usd == pytest.approx(0.03)

    def test_session_total_input_output_tokens(self):
        tracker = CostTracker(model="sonnet")
        tracker.start_request()
        tracker.track_tokens(input_tokens=1000, output_tokens=200)
        tracker.end_request()
        tracker.start_request()
        tracker.track_tokens(input_tokens=500, output_tokens=100)
        tracker.end_request()
        assert tracker.session.total_input_tokens == 1500
        assert tracker.session.total_output_tokens == 300

    def test_estimate_cost_with_known_model(self):
        tracker = CostTracker(model="sonnet")
        tracker.start_request()
        tracker.track_tokens(input_tokens=1_000_000, output_tokens=0)
        # Sonnet input pricing is $3.0 per million tokens
        assert tracker.current_request.estimated_cost_usd == pytest.approx(3.0)
        tracker.end_request()

    def test_estimate_cost_with_unknown_model_defaults_to_sonnet(self):
        tracker = CostTracker(model="some-unknown-model-xyz")
        tracker.start_request()
        tracker.track_tokens(input_tokens=1_000_000, output_tokens=0)
        # Should default to sonnet pricing
        expected = PRICING["sonnet"]["input"]
        assert tracker.current_request.estimated_cost_usd == pytest.approx(expected)
        tracker.end_request()


class TestCostTrackerEdgeCases:
    """CostTracker edge case tests."""

    def test_track_tokens_without_start_request_auto_starts(self):
        tracker = CostTracker(model="sonnet")
        assert tracker.current_request is None
        tracker.track_tokens(input_tokens=100, output_tokens=50)
        assert tracker.current_request is not None
        assert tracker.current_request.input_tokens == 100

    def test_end_request_without_active_request_returns_none(self):
        tracker = CostTracker(model="sonnet")
        result = tracker.end_request()
        assert result is None

    def test_session_budget_tracking(self):
        tracker = CostTracker(model="sonnet", session_budget_usd=1.0)
        tracker.start_request()
        tracker.track_reported_cost(0.5)
        tracker.end_request()
        assert tracker.session.budget_remaining == pytest.approx(0.5)
        assert tracker.session.is_over_budget is False

        tracker.start_request()
        tracker.track_reported_cost(0.6)
        tracker.end_request()
        assert tracker.session.is_over_budget is True
        assert tracker.session.budget_remaining == pytest.approx(-0.1)

    def test_multiple_requests_accumulate(self):
        tracker = CostTracker(model="sonnet")
        for i in range(5):
            tracker.start_request()
            tracker.track_tokens(input_tokens=100, output_tokens=50)
            tracker.track_reported_cost(0.001)
            tracker.end_request()
        assert len(tracker.session.records) == 5
        assert tracker.session.total_cost_usd == pytest.approx(0.005)
        assert tracker.session.total_input_tokens == 500
        assert tracker.session.total_output_tokens == 250


class TestUsageRecord:
    """UsageRecord tests."""

    def test_total_tokens_property(self):
        record = UsageRecord(input_tokens=1000, output_tokens=200)
        assert record.total_tokens == 1200

    def test_defaults(self):
        record = UsageRecord()
        assert record.input_tokens == 0
        assert record.output_tokens == 0
        assert record.model == ""
        assert record.cost_usd is None
        assert record.estimated_cost_usd == 0.0


class TestSessionUsage:
    """SessionUsage tests."""

    def test_budget_remaining_when_no_budget(self):
        session = SessionUsage()
        assert session.budget_remaining is None

    def test_is_over_budget_when_no_budget(self):
        session = SessionUsage()
        assert session.is_over_budget is False

    def test_total_cost_uses_reported_then_estimated(self):
        session = SessionUsage()
        # Record with reported cost
        session.records.append(UsageRecord(cost_usd=0.01, estimated_cost_usd=0.005))
        # Record without reported cost (uses estimated)
        session.records.append(UsageRecord(cost_usd=None, estimated_cost_usd=0.003))
        assert session.total_cost_usd == pytest.approx(0.013)


# Need pytest import for approx
import pytest
