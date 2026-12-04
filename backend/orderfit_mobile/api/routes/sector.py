from fastapi import APIRouter
from sqlalchemy import text

from orderfit_mobile.api.deps import Business
from orderfit_mobile.contracts.costing import PackagingEstimate, PackagingItems
from orderfit_mobile.contracts.identity import SectorProfile
from orderfit_mobile.errors import ApiError

router = APIRouter(prefix="/businesses/{business_id}/sector", tags=["business"])


@router.get("")
def read_sector(access: Business) -> SectorProfile:
    value = access.db.execute(
        text("SELECT sector FROM mobile.business WHERE id=:id"), {"id": access.business_id}
    ).scalar_one()
    return SectorProfile(sector=value)


@router.post("/packaging-estimate")
def estimate_packaging(body: PackagingItems, access: Business) -> PackagingEstimate:
    try:
        body.validate_sector(read_sector(access).sector)
    except ValueError as exc:
        raise ApiError(422, "INVALID_PACKAGING_ITEM", str(exc)) from exc
    return PackagingEstimate(amount_minor=str(body.amount_minor()))


@router.patch("")
def save_sector(body: SectorProfile, access: Business) -> SectorProfile:
    if access.role != "owner":
        raise ApiError(403, "SECTOR_FORBIDDEN", "Only the owner can change the business sector.")
    access.db.execute(
        text("UPDATE mobile.business SET sector=:sector WHERE id=:id"),
        {"id": access.business_id, "sector": body.sector},
    )
    return body
