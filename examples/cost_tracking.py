#!/usr/bin/env python3
"""Cost tracking example.

Usage:
    python examples/cost_tracking.py

Demonstrates:
- Creating StreamCLI with a session budget
- Making multiple requests and tracking cost after each
- Accessing cost_tracker.session for accumulated usage
- Checking budget remaining and per-request cost
- Handling BudgetExceededError when the budget is exceeded
"""

import sys

from stream_claude import (
    BudgetExceededError,
    CLINotFoundError,
    ProcessError,
    StreamCLI,
)


def main() -> None:
    # Set a session budget of $0.50
    cli = StreamCLI(
        model="sonnet",
        session_budget_usd=0.50,
    )

    prompts = [
        "What is 2 + 2? Answer in one word.",
        "Name 3 prime numbers. Be brief.",
        "What color is the sky? One sentence.",
    ]

    try:
        for i, prompt in enumerate(prompts, 1):
            print(f"\n--- Request {i} ---")
            print(f"Prompt: {prompt}")

            # Check budget before making the request
            session = cli.cost_tracker.session
            if session.is_over_budget:
                print("Budget exhausted, stopping.")
                break

            result = cli.ask(prompt)
            print(f"Response: {result.text}")

            # Show per-request cost
            if result.cost_usd is not None:
                print(f"Request cost:     ${result.cost_usd:.4f}")
            else:
                print("Request cost:     N/A (not reported)")

            # Show accumulated session stats
            session = cli.cost_tracker.session
            print(f"Session total:    ${session.total_cost_usd:.4f}")
            print(f"Total tokens:     {session.total_input_tokens} in"
                  f" / {session.total_output_tokens} out")

            remaining = session.budget_remaining
            if remaining is not None:
                print(f"Budget remaining: ${remaining:.4f}")

        # Final summary
        session = cli.cost_tracker.session
        print("\n" + "=" * 40)
        print("Session Summary")
        print("=" * 40)
        print(f"Requests made:    {len(session.records)}")
        print(f"Total cost:       ${session.total_cost_usd:.4f}")
        print(f"Total input:      {session.total_input_tokens} tokens")
        print(f"Total output:     {session.total_output_tokens} tokens")
        if session.budget_usd is not None:
            print(f"Budget:           ${session.budget_usd:.2f}")
            remaining = session.budget_remaining
            if remaining is not None:
                print(f"Remaining:        ${remaining:.4f}")

    except BudgetExceededError as exc:
        print(f"\nBudget exceeded: {exc}", file=sys.stderr)
        # Still print what we have so far
        session = cli.cost_tracker.session
        print(f"Total spent: ${session.total_cost_usd:.4f}", file=sys.stderr)
        sys.exit(1)
    except CLINotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
    except ProcessError as exc:
        print(f"Process error (exit code {exc.exit_code}): {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
