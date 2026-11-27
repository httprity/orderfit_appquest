from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header

from orderfit_mobile.api.deps import BearerDigest, Business
from orderfit_mobile.contracts.bundles import (
    ApprovalView,
    ApproveBundleRequest,
    BundleView,
    ExecuteBundleRequest,
    ExecutionRunView,
    PrepareBundleRequest,
)
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.bundles import (
    approve_bundle,
    execute_bundle,
    get_bundle,
    get_execution_run,
    list_order_bundles,
    prepare_bundle,
)

router = APIRouter(prefix="/businesses/{business_id}", tags=["bundles"])

IdempotencyKey = Annotated[UUID, Header(alias="Idempotency-Key")]


@router.get("/orders/{order_id}/bundles", response_model=list[BundleView])
def list_bundles(order_id: UUID, scope: Business) -> list[BundleView]:
    return list_order_bundles(scope.db, scope.business_id, order_id)


@router.post("/orders/{order_id}/bundles", response_model=BundleView, status_code=201)
def create_bundle(
    order_id: UUID,
    body: PrepareBundleRequest,
    key: IdempotencyKey,
    scope: Business,
) -> BundleView:
    if scope.role not in {"owner", "risk_officer", "commercial_lead"}:
        raise ApiError(403, "BUNDLE_WRITE_FORBIDDEN", "This role cannot prepare action bundles.")
    return prepare_bundle(scope.db, scope.business_id, scope.user_id, key, order_id, body)


@router.get("/bundles/{bundle_id}", response_model=BundleView)
def read_bundle(bundle_id: UUID, scope: Business) -> BundleView:
    return get_bundle(scope.db, scope.business_id, bundle_id)


@router.post("/bundles/{bundle_id}/approvals", response_model=ApprovalView, status_code=201)
def create_approval(
    bundle_id: UUID,
    body: ApproveBundleRequest,
    key: IdempotencyKey,
    digest: BearerDigest,
    scope: Business,
) -> ApprovalView:
    if scope.role not in {"owner", "risk_officer"}:
        raise ApiError(403, "APPROVAL_FORBIDDEN", "This role cannot approve action bundles.")
    return approve_bundle(
        scope.db, scope.business_id, scope.user_id, digest, key, bundle_id, body
    )


@router.post("/bundles/{bundle_id}/execute", response_model=ExecutionRunView, status_code=201)
def create_execution_run(
    bundle_id: UUID,
    body: ExecuteBundleRequest,
    key: IdempotencyKey,
    scope: Business,
) -> ExecutionRunView:
    if scope.role not in {"owner", "risk_officer"}:
        raise ApiError(403, "EXECUTION_FORBIDDEN", "This role cannot execute action bundles.")
    return execute_bundle(scope.db, scope.business_id, scope.user_id, key, bundle_id, body)


@router.get("/execution-runs/{run_id}", response_model=ExecutionRunView)
def read_execution_run(run_id: UUID, scope: Business) -> ExecutionRunView:
    return get_execution_run(scope.db, scope.business_id, run_id)
