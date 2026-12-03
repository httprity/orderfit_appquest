from orderfit_mobile.services.evaluations import compute_order_evaluation


def assess(*, advance_bps=0, policy=None, opening="10000"):
    return compute_order_evaluation({
        "opening_cash": {"amount_minor": opening, "as_of_date": "2026-12-16"},
        "reserve_policy": {"min_reserve_minor": "5000"},
        "records_coverage": {"complete_through": "2027-03-31"},
        "policy": policy,
        "order": {
            "order_date": "2026-12-16",
            "delivery_date": "2026-12-22",
            "order_value_minor": "20000",
            "payment_terms": {
                "advance_bps": advance_bps,
                "advance_date": "2026-12-16" if advance_bps else None,
                "remaining_date": "2026-12-22",
            },
            "costs": [{
                "id": "supplier",
                "kind": "supplier_payment",
                "date": "2026-12-24",
                "amount_minor": "7000",
            }],
        },
    }).summary.current_plan


def test_downside_controls_headline_and_acceptance_independently_of_normal():
    plan = assess()
    scenarios = {item.scenario: item for item in plan.scenarios}
    assert plan.headline.scenario == "downside"
    assert plan.headline.lowest_cash_minor == 3000
    assert scenarios["base"].lowest_cash_minor == 10000
    assert scenarios["severe"].scenario == "severe"
    assert not plan.eligible_to_accept


def test_snapshot_advance_cap_changes_eligibility_without_rewriting_cash_flows():
    unlimited = assess(advance_bps=4000, opening="20000")
    capped = assess(advance_bps=4000, opening="20000", policy={"max_advance_bps": 3000})
    assert unlimited.eligible_to_accept
    assert not capped.eligible_to_accept
    assert [item["rule"] for item in capped.policy_violations] == ["MAX_ADVANCE"]
    assert capped.cash_schedule == unlimited.cash_schedule

