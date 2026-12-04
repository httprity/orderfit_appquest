from typing import Literal

from orderfit_mobile.contracts.confirmed_context import ConfirmedContextRequest
from orderfit_mobile.engine.fitting import FitRequest, FitResponse
from orderfit_mobile.engine.models import BusinessPolicy


class ExactFitRequest(FitRequest):
    mode: Literal["preview", "minimum_advance"] = "preview"


class FitPreviewRequest(ConfirmedContextRequest):
    request: ExactFitRequest


class FitPreviewResponse(FitResponse):
    policy: BusinessPolicy
