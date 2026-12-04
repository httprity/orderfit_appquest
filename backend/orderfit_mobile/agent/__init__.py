"""OrderFit AI agent (BE-09). Advisory only; the deterministic engine owns every figure.

Public entry point for the backend::

    from orderfit_mobile.agent import AgentSettings, run_what_if
    response = run_what_if(question, confirmed_snapshot_payload, settings=AgentSettings())

Ask OrderFit v2 (order-specific, exact plans, English / Bangla / Banglish)::

    from orderfit_mobile.agent import AskRequest, OrderContext, ask_orderfit
    # engine_input: mapped by the evaluation service, as for an evaluation
    response = ask_orderfit(AskRequest.model_validate(body), OrderContext(..., engine_input=ei))

See docs/appquest/ai-agent/README.md.
"""

from orderfit_mobile.agent.ask import ask_orderfit, reject_context
from orderfit_mobile.agent.ask_contracts import AskRequest, AskResponse, ContextRef, OrderContext
from orderfit_mobile.agent.contracts import AgentContext, WhatIfRequest, WhatIfResponse
from orderfit_mobile.agent.provider import Provider
from orderfit_mobile.agent.settings import AgentSettings
from orderfit_mobile.agent.whatif import run_what_if

__all__ = [
    "AgentContext", "AgentSettings", "AskRequest", "AskResponse", "ContextRef", "OrderContext",
    "Provider", "WhatIfRequest", "WhatIfResponse", "ask_orderfit", "reject_context", "run_what_if",
]
