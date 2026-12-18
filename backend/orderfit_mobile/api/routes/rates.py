"""Daily reference quotes. Cache a successful response per API process."""

import json
import os
import time
from threading import Lock
from urllib.parse import quote as encode_url_component
from urllib.request import build_opener

from fastapi import APIRouter
from pydantic import BaseModel, Field

from orderfit_mobile.errors import ApiError
from orderfit_mobile.http_transport import RefuseRedirects

router = APIRouter(tags=["currency"])
_lock = Lock()


class Rates(BaseModel):
    updated: int = Field(gt=0)
    rates: dict[str, float]


_cached: Rates | None = None
_retry_after = 0.0


@router.get("/exchange-rates")
def exchange_rates() -> Rates:
    global _cached, _retry_after
    with _lock:
        if _cached and _cached.updated + 86400 > time.time():
            return _cached
        if time.monotonic() < _retry_after:
            if _cached:
                return _cached
            raise ApiError(503, "RATES_UNAVAILABLE", "Exchange rates are unavailable.")
        key = os.environ.get("EXCHANGE_RATE_API_KEY")
        url = (
            f"https://v6.exchangerate-api.com/v6/{encode_url_component(key, safe='')}/latest/BDT"
            if key
            else "https://open.er-api.com/v6/latest/BDT"
        )
        try:
            with build_opener(RefuseRedirects()).open(url, timeout=5) as response:
                data = json.load(response)
            if data["result"] != "success" or data["base_code"] != "BDT":
                raise ValueError
            table = data.get("rates") or data["conversion_rates"]
            quote = Rates(
                updated=data["time_last_update_unix"],
                rates={c: table[c] for c in ("BDT", "USD", "EUR", "GBP", "INR", "CNY")},
            )
            if quote.rates["BDT"] != 1 or not all(0 < r < 1000000 for r in quote.rates.values()):
                raise ValueError
            _retry_after = time.monotonic() + 3600
            _cached = quote
            return quote
        except (ValueError, OSError, TypeError, KeyError):
            _retry_after = time.monotonic() + 60
            if _cached:
                return _cached
            raise ApiError(503, "RATES_UNAVAILABLE", "Exchange rates are unavailable.") from None
