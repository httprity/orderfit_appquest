"""Applink scaffold contracts: payload field names, ACK shape, provisioning guard, boundaries.

These guard the scaffold only. Behavioural tests for the real client and callback
processing belong to tasks BE-03 / BE-04 / QA-02.
"""

import ast
import asyncio
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from orderfit.applink.callbacks import router
from orderfit.applink.client import ApplinkClient, ApplinkNotProvisioned
from orderfit.applink.config import ApplinkService, ApplinkSettings
from orderfit.applink.models import (
    CaasDebitRequest,
    ChargingNotificationCallback,
    OtpVerifyResponse,
    SubscriberNotificationCallback,
)
from orderfit.applink.status import ACK_BODY

PKG = Path(__file__).resolve().parents[1] / "orderfit"


def test_caas_debit_serializes_capital_currency():
    body = CaasDebitRequest(externalTrxId="t-1", amount="5.00", subscriberId="tel:8801900000000")
    dumped = body.model_dump(by_alias=True)
    assert dumped["Currency"] == "BDT"
    assert "currency" not in dumped


def test_subscriber_notification_drops_password():
    parsed = SubscriberNotificationCallback.model_validate(
        {"applicationId": "APP_1", "password": "secret", "subscriberId": "tel:8801900000000",
         "frequency": "monthly", "status": "REGISTERED", "timeStamp": "20120113082110"}
    )
    assert "password" not in parsed.model_dump()


def test_responses_accept_bare_numbers_and_unknown_fields():
    parsed = OtpVerifyResponse.model_validate(
        {"statusCode": "S1000", "subscriberId": "tel:8801900000000", "extra": 1}
    )
    assert parsed.subscriberId == "tel:8801900000000"
    charge = ChargingNotificationCallback.model_validate({"paidAmount": 5, "statusCode": "S1000"})
    assert charge.paidAmount == "5"


@pytest.mark.parametrize("path", [
    "/applink/callbacks/sms/mo",
    "/applink/callbacks/sms/delivery-report",
    "/applink/callbacks/ussd",
    "/applink/callbacks/subscription/notification",
    "/applink/callbacks/caas/notification",
])
def test_callbacks_acknowledge_even_malformed_bodies(path):
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)
    assert client.post(path, json={"x": 1}).json() == ACK_BODY
    assert client.post(path, content=b"not json").json() == ACK_BODY


def test_client_refuses_unprovisioned_service():
    client = ApplinkClient(ApplinkSettings(app_id=None, password=None))
    with pytest.raises(ApplinkNotProvisioned):
        asyncio.run(client.base_size())
    assert not ApplinkSettings(app_id="APP_1").is_enabled(ApplinkService.SMS_SEND)


def test_engine_and_agent_never_import_applink():
    offenders = []
    for sub in ("engine", "agent"):
        for path in (PKG / sub).rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                names = []
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    names = [node.module]
                offenders += [f"{path.relative_to(PKG)}: {n}" for n in names
                              if n.startswith("orderfit.applink")]
    assert not offenders, "engine/ and agent/ must not reach Applink:\n" + "\n".join(offenders)
