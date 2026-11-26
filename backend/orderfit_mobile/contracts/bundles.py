from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StringConstraints, field_validator

from orderfit_mobile.contracts.orders import HashHex

RecipientEmail = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=3,
        max_length=254,
        pattern=r"^[^\s\x00@]+@[^\s\x00@]+\.[^\s\x00@]+$",
    ),
]


class PrepareBundleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evaluation_id: UUID
    option_key: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)
    ]
    recipient: RecipientEmail
    expected_version: Annotated[StrictInt, Field(ge=1)]
    expected_input_version: Annotated[StrictInt, Field(ge=1)]
    expected_financial_revision: Annotated[StrictInt, Field(ge=1)]
    source_expires_at: datetime | None = None

    @field_validator("source_expires_at")
    @classmethod
    def require_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("Timestamp must include timezone")
        return value


class ApprovalView(BaseModel):
    id: UUID
    business_id: UUID
    bundle_id: UUID
    order_id: UUID
    bundle_hash: HashHex
    decision: Literal["approved"] = "approved"
    step_up_grant_id: UUID
    approved_by: UUID
    approved_at: datetime


class BundleView(BaseModel):
    id: UUID
    business_id: UUID
    order_id: UUID
    evaluation_id: UUID
    snapshot_id: UUID
    order_version: int
    input_version: int
    financial_revision: int
    option_key: str
    purpose: Literal["send_message"] = "send_message"
    channel: Literal["email"] = "email"
    sandbox_mode: Literal[True] = True
    recipient: str
    subject: str
    body: str
    bundle_hash: HashHex
    created_by: UUID
    created_at: datetime
    expires_at: datetime
    is_stale: bool = False
    approval: ApprovalView | None = None
    execution: "ExecutionRunView | None" = None


class ApproveBundleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bundle_id: UUID
    bundle_hash: HashHex
    step_up_grant_id: UUID
    expected_version: Annotated[StrictInt, Field(ge=1)]
    expected_input_version: Annotated[StrictInt, Field(ge=1)]
    expected_financial_revision: Annotated[StrictInt, Field(ge=1)]


class ExecuteBundleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approval_id: UUID
    bundle_hash: HashHex
    expected_version: Annotated[StrictInt, Field(ge=1)]
    expected_input_version: Annotated[StrictInt, Field(ge=1)]
    expected_financial_revision: Annotated[StrictInt, Field(ge=1)]


class SandboxReceiptView(BaseModel):
    mode: Literal["sandbox"] = "sandbox"
    simulated_transport: Literal["none"] = "none"
    channel: Literal["email"] = "email"
    purpose: Literal["send_message"] = "send_message"
    recipient: str
    subject: str
    bundle_hash: HashHex
    approval_id: UUID
    recorded_at: datetime


class ExecutionRunView(BaseModel):
    id: UUID
    business_id: UUID
    bundle_id: UUID
    approval_id: UUID
    order_id: UUID
    bundle_hash: HashHex
    purpose: Literal["send_message"] = "send_message"
    channel: Literal["email"] = "email"
    sandbox_mode: Literal[True] = True
    status: Literal["recorded"] = "recorded"
    recipient: str
    subject: str
    body: str
    receipt: SandboxReceiptView
    executed_by: UUID
    executed_at: datetime
