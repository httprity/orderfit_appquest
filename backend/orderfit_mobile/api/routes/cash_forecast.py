from typing import Annotated

from fastapi import APIRouter, Query

from orderfit_mobile.api.deps import Business
from orderfit_mobile.contracts.cash_forecast import CashForecastView
from orderfit_mobile.services.cash_forecast import read_cash_forecast

router = APIRouter(prefix="/businesses/{business_id}/cash-forecast", tags=["cash forecast"])


@router.get("", response_model=CashForecastView)
def cash_forecast(access: Business, days: Annotated[int, Query(ge=1, le=366)] = 30):
    return read_cash_forecast(access.db, access.business_id, days)
