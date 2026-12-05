"""engine-0.8.0: evaluation identity and freshness."""

from datetime import timedelta

from orderfit_mobile.engine import ENGINE_VERSION, analyse, freshness, stamp, with_business_baseline
from orderfit_mobile.engine.models import EngineInput

from .test_business_baseline import business, order_input
from .test_ledger import AS_OF, BAL, obl, settle, txn

DAY = timedelta(days=1)


def changed(engine_input, **updates):
    raw = engine_input.model_dump(mode="python")
    for path, value in updates.items():
        target = raw
        *parents, leaf = path.split("__")
        for p in parents:
            target = target[p]
        target[leaf] = value
    return EngineInput.model_validate(raw)


def test_stamp_hash_is_the_result_hash():
    engine_input = order_input()
    assert stamp(engine_input).input_hash == analyse(engine_input).input_hash
    assert stamp(engine_input).calculator_version == ENGINE_VERSION


def test_unchanged_input_is_current():
    engine_input = order_input()
    assert freshness(stamp(engine_input), order_input()).status == "current"


def test_each_kind_of_change_makes_the_result_stale_and_names_it():
    base = order_input()
    s = stamp(base)
    cases = {
        "CASH_RECORDS_CHANGED": changed(base, opening_balance=1),
        "ORDER_TERMS_CHANGED": changed(base, order__revenue=300_001),
        "RESERVE_OR_POLICY_CHANGED": changed(base, reserve=1),
        "STRESS_SETTINGS_CHANGED": changed(base, scenarios__severe={"cost_overrun_bps": 100}),
        "SOURCE_REVISION_CHANGED": changed(base, source_revisions={"policy": "p2"}),
        "FINANCING_CHANGED": changed(base, hypothetical_financing={
            "principal_minor": 10, "disbursement_date": AS_OF, "repayment_date": AS_OF + DAY,
            "fee_minor": 0, "fee_timing": "paid_at_repayment", "interest_basis": "none"}),
    }
    for reason, current in cases.items():
        result = freshness(s, current)
        assert result.status == "stale" and result.reasons == [reason], reason
    policy = changed(base, policy={"reserve_buffer_minor": 5})
    assert freshness(s, policy).reasons == ["RESERVE_OR_POLICY_CHANGED"]


def test_engine_version_change_is_stale():
    engine_input = order_input()
    old = stamp(engine_input, calculator_version="engine-0.7.0")
    assert freshness(old, engine_input).reasons == ["ENGINE_VERSION_CHANGED"]


def test_a_settlement_change_in_the_ledger_invalidates_the_evaluation():
    def book(amount):
        return business(
            transactions=[txn("t1", BAL - DAY, 100_000)],
            obligations=[obl("inv", 100_000, AS_OF + 5 * DAY)],
            settlements=[settle("s1", "t1", "inv", amount)],
        )

    first = with_business_baseline(order_input(), book(40_000)).engine_input
    second = with_business_baseline(order_input(), book(60_000)).engine_input
    result = freshness(stamp(first), second)
    assert result.status == "stale"
    assert result.reasons == ["CASH_RECORDS_CHANGED", "SOURCE_REVISION_CHANGED"]


def test_inputs_without_new_fields_keep_their_hash():
    """exclude_none: an engine-0.7.0-shaped input hashes the same under engine-0.8.0."""
    engine_input = order_input()
    payload = engine_input.model_dump(mode="json", exclude_none=True)
    for key in ("order_id", "source_revisions"):
        assert key not in payload
    assert all("origin" not in e for e in payload["baseline_events"])
