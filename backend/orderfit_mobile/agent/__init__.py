"""OrderFit AI agent (BE-09). Advisory only; the deterministic engine owns every figure.

Public entry point for the backend::

    from orderfit_mobile.agent import AgentSettings, run_what_if
    response = run_what_if(question, confirmed_snapshot_payload, settings=AgentSettings())

See docs/appquest/ai-agent/README.md.
"""

from orderfit_mobile.agent.contracts import AgentContext, WhatIfRequest, WhatIfResponse
from orderfit_mobile.agent.settings import AgentSettings
from orderfit_mobile.agent.whatif import run_what_if

__all__ = ["AgentContext", "AgentSettings", "WhatIfRequest", "WhatIfResponse", "run_what_if"]
