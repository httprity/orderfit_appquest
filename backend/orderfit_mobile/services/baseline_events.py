"""Map reviewed cash records to the engine's baseline event vocabulary."""

import json
from datetime import date

from orderfit_mobile.engine.models import EventInput, Stress


def baseline_events(
    obligations: list[dict], postings: list[dict], cheques: list[dict]
) -> list[EventInput]:
    baseline_events: list[EventInput] = []
    for idx, ob in enumerate(obligations):
        forecast_date = ob.get("forecast_date", ob["event_date"])
        forecast_amount = int(ob.get("forecast_amount_minor") or ob["amount_minor"])
        if forecast_date is None or forecast_amount == 0:
            continue
        default_kind = "ar_collection" if ob["direction"] == "in" else "ap_payment"
        baseline_events.append(
            EventInput(
                id=str(ob.get("id") or f"ob_{idx}"),
                date=date.fromisoformat(forecast_date),
                amount=forecast_amount,
                direction=ob["direction"],
                kind=ob.get("kind") or default_kind,
                certainty=ob.get("certainty") or "confirmed",
                invoice_ref=ob.get("invoice_ref"),
            )
        )
    for cp in postings:
        baseline_events.append(
            EventInput(
                id=f"cp:{cp['id']}",
                date=date.fromisoformat(cp["effective_date"]),
                amount=int(cp["amount_minor"]),
                direction=cp["direction"],
                kind="other",
                certainty="confirmed",
            )
        )

    baseline_events.extend(
        EventInput.model_validate_json(json.dumps(event))
        for event in cheques
    )
    return baseline_events


def baseline_stresses() -> dict[str, Stress]:
    return {
        "downside": Stress(order_receipt_delay_days=15, ar_delay_days=5, cost_overrun_bps=0),
        "severe": Stress(order_receipt_delay_days=45, ar_delay_days=15, cost_overrun_bps=300),
    }
