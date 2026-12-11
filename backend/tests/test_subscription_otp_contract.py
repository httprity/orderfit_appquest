"""The subscription PIN contract accepts AppLink's live PIN length."""

from uuid import uuid4

import pytest
from pydantic import ValidationError

from orderfit_mobile.contracts.applink import SubscriptionOtpVerifyRequest


@pytest.mark.parametrize("otp", ["12345", "1234", "123456", "1234567890", " 54321 "])
def test_accepts_carrier_pin_lengths(otp):
    assert SubscriptionOtpVerifyRequest(attempt_id=uuid4(), otp=otp).otp == otp.strip()


@pytest.mark.parametrize("otp", ["123", "12345678901", "12a45", ""])
def test_rejects_malformed_pins(otp):
    with pytest.raises(ValidationError):
        SubscriptionOtpVerifyRequest(attempt_id=uuid4(), otp=otp)
