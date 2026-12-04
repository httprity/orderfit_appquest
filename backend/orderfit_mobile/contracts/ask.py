from typing import Annotated

from pydantic import Field

from orderfit_mobile.agent import AskRequest, ContextRef


class MobileAskContext(ContextRef):
    input_version: Annotated[int, Field(ge=1, strict=True)]
    financial_revision: Annotated[int, Field(ge=1, strict=True)]


class MobileAskRequest(AskRequest):
    context: MobileAskContext
