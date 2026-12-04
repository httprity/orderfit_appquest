from typing import Annotated
from uuid import UUID

from pydantic import Field

from orderfit_mobile.agent import AskRequest, AskResponse, ContextRef
from orderfit_mobile.contracts.financial_views import FinancialSummaryResponse
from orderfit_mobile.contracts.fit import FitComparisonResponse


class MobileAskContext(ContextRef):
    snapshot_id: UUID
    input_version: Annotated[int, Field(ge=1, strict=True)]
    financial_revision: Annotated[int, Field(ge=1, strict=True)]


class MobileAskRequest(AskRequest):
    context: MobileAskContext



class MobileAskResponse(AskResponse):
    original: FinancialSummaryResponse | None = None
    hypothetical: FinancialSummaryResponse | None = None
    comparisons: list[FitComparisonResponse] = Field(default_factory=list)
