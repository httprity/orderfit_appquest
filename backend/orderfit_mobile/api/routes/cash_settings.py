from fastapi import APIRouter

from orderfit_mobile.api.deps import Business
from orderfit_mobile.contracts.cash_settings import (
    CashSettingsUpdate,
    CashSettingsView,
    Day,
    OpeningCashReconciliationView,
)
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.cash_settings import read_cash_settings, save_cash_settings
from orderfit_mobile.services.opening_reconciliation import read_opening_reconciliation

router = APIRouter(prefix="/businesses/{business_id}/cash-settings", tags=["cash settings"])


@router.get("", response_model=CashSettingsView)
def cash_settings(access: Business) -> CashSettingsView:
    return read_cash_settings(access.db, access.business_id)


@router.get("/opening-reconciliation", response_model=OpeningCashReconciliationView)
def opening_reconciliation(cutoff: Day, access: Business) -> OpeningCashReconciliationView:
    return read_opening_reconciliation(access.db, access.business_id, cutoff)


@router.patch("", response_model=CashSettingsView)
def update_cash_settings(body: CashSettingsUpdate, access: Business) -> CashSettingsView:
    if access.role not in {"owner", "risk_officer"}:
        raise ApiError(403, "CASH_SETTINGS_FORBIDDEN", "This role cannot update cash settings.")
    if "records_coverage" in body.model_fields_set and access.role != "owner":
        raise ApiError(403, "RECORDS_COVERAGE_FORBIDDEN", "Only the owner can update coverage.")
    return save_cash_settings(access.db, access.business_id, body, actor=access.user_id)
