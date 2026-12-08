"""Process start must not send SMS."""

from __future__ import annotations

import asyncio
import inspect
from threading import Event

from orderfit_mobile.services import pro_reconciliation, pro_sms
from orderfit_mobile.services.pro_reconciliation import subscription_reconciler


class _IdleCarrier:
    class settings:
        @staticmethod
        def has_secure_endpoint(service: object) -> bool:
            del service
            return False


def test_process_start_does_not_send_sms(monkeypatch):
    started = Event()
    sent: list[str] = []

    monkeypatch.setattr(
        pro_reconciliation,
        "process_report_settlements",
        lambda engine: started.set(),
    )
    monkeypatch.setattr(pro_reconciliation, "reconcile_cancellation", lambda engine, client: None)
    monkeypatch.setattr(pro_reconciliation, "reconcile_subscriptions", lambda engine, client: None)
    monkeypatch.setattr(pro_sms, "dispatch_alert", lambda engine, client: sent.append("sms"))

    async def once() -> None:
        async with subscription_reconciler(object(), _IdleCarrier()):
            assert await asyncio.to_thread(started.wait, 2)

    asyncio.run(once())
    source = inspect.getsource(subscription_reconciler)
    assert "dispatch_alert" not in source
    assert "send_sms" not in source
    assert sent == []
