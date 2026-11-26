"""Developer-only what-if console. Not used by the API.

    uv run python -m orderfit_mobile.agent.cli                       # interactive, template mode
    uv run python -m orderfit_mobile.agent.cli -q "What if the customer pays 15 days late?"
    uv run python -m orderfit_mobile.agent.cli --mode mock --mock-replies replies.json -q "..."
    uv run python -m orderfit_mobile.agent.cli --mode live -q "..."  # needs ORDERFIT_MOBILE_AI_*
    uv run python -m orderfit_mobile.agent.cli --json -q "..."       # full response JSON

The default order is ``samples/of01_snapshot.json`` (synthetic, from reference case OF-01).
Use ``--snapshot`` to load another confirmed snapshot payload. Nothing is written anywhere.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from orderfit_mobile.agent.changes import bdt
from orderfit_mobile.agent.contracts import WhatIfResponse
from orderfit_mobile.agent.provider import MockProvider
from orderfit_mobile.agent.settings import AgentSettings
from orderfit_mobile.agent.whatif import run_what_if

SAMPLE = Path(__file__).parent / "samples" / "of01_snapshot.json"


def _money(value: str) -> str:
    return bdt(int(value))


def render(r: WhatIfResponse) -> str:
    lines = [f"Status: {r.status}    Provenance: {r.provenance}"]
    if r.language.fallback_code:
        lines.append(f"AI fallback: {r.language.fallback_code}")
    if r.language.model:
        lines.append(f"Model: {r.language.model}  response: {r.language.response_id}")
    if r.error:
        lines.append(f"Error: {r.error.code}: {r.error.message}")
    if r.clarification:
        lines.append(f"Assistant: {r.clarification}")
    if r.applied_changes:
        lines.append("Validated changes:")
        lines += [f"  - {c.kind} = {c.value}  ({c.description})" for c in r.applied_changes]
    if r.comparison:
        c = r.comparison
        lines.append(
            f"Plan: {c.original_option_key} -> {c.updated_option_key}   "
            f"Risk: {c.original_risk_level} -> {c.updated_risk_level}   "
            f"Decision: {c.original_decision} -> {c.updated_decision}"
        )
        lines.append(
            f"Profit: {_money(c.original_profit_minor)} -> {_money(c.updated_profit_minor)}"
        )
        lines.append(f"  {'scenario':9} {'lowest cash':>32} {'funding gap':>30} {'short days':>11}")
        for s in c.scenarios:
            lines.append(
                f"  {s.scenario:9} {_money(s.original_lowest_balance_minor):>15} -> "
                f"{_money(s.updated_lowest_balance_minor):<15}"
                f"{_money(s.original_max_funding_gap_minor):>13} -> "
                f"{_money(s.updated_max_funding_gap_minor):<13}"
                f"{s.original_shortage_days:>4} -> {s.updated_shortage_days}"
            )
    if r.explanation:
        lines.append("Explanation:")
        lines += [f"  {s}" for s in r.explanation]
    if r.short_summary:
        lines.append(f"Short summary ({len(r.short_summary)} chars): {r.short_summary}")
    for w in r.warnings:
        lines.append(f"Warning {w.code}: {w.message}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OrderFit AI what-if console (development only)")
    parser.add_argument("-q", "--question", help="ask one question and exit")
    parser.add_argument("--snapshot", type=Path, default=SAMPLE, help="confirmed snapshot JSON")
    parser.add_argument(
        "--mode",
        choices=["template", "recorded", "live", "mock"],
        help="overrides ORDERFIT_MOBILE_AI_MODE; mock needs --mock-replies",
    )
    parser.add_argument(
        "--mock-replies", type=Path, help="JSON: {question: model-intent object or failure code}"
    )
    parser.add_argument("--json", action="store_true", help="print the full response as JSON")
    args = parser.parse_args(argv)

    snapshot = json.loads(args.snapshot.read_text(encoding="utf-8"))
    provider = None
    if args.mode == "mock":
        replies = {}
        if args.mock_replies:
            raw = json.loads(args.mock_replies.read_text(encoding="utf-8"))
            replies = {k.strip().lower(): v for k, v in raw.items()}
        provider = MockProvider(replies=replies)
        settings = AgentSettings(mode="live")
    else:
        settings = AgentSettings(mode=args.mode) if args.mode else AgentSettings()
    print(f"Settings: {json.dumps(settings.public_summary())}", file=sys.stderr)

    def ask(question: str) -> None:
        response = run_what_if(question, snapshot, settings=settings, provider=provider)
        print(response.model_dump_json(indent=1) if args.json else render(response))

    if args.question:
        ask(args.question)
        return 0
    print("Ask a what-if question about the order (empty line to quit).")
    while True:
        try:
            question = input("> ").strip()
        except EOFError:
            break
        if not question:
            break
        ask(question)
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
