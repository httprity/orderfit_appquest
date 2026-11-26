from fastapi import APIRouter

from orderfit_mobile.api.deps import Business
from orderfit_mobile.contracts.cash_settings import CashSettingsUpdate, CashSettingsView
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.cash_settings import read_cash_settings, save_cash_settings

router = APIRouter(prefix="/businesses/{business_id}/cash-settings", tags=["cash settings"])


@router.get("", response_model=CashSettingsView)
def cash_settings(access: Business) -> CashSettingsView:
    return read_cash_settings(access.db, access.business_id)


@router.patch("", response_model=CashSettingsView)
def update_cash_settings(body: CashSettingsUpdate, access: Business) -> CashSettingsView:
    if access.role not in {"owner", "risk_officer"}:
        raise ApiError(403, "CASH_SETTINGS_FORBIDDEN", "This role cannot update cash settings.")
    return save_cash_settings(access.db, access.business_id, body, body.expected_financial_revision)
