from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ConfirmedContextRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    snapshot_id: UUID
    expected_input_version: Annotated[int, Field(ge=1)]
    expected_financial_revision: Annotated[int, Field(ge=1)]
