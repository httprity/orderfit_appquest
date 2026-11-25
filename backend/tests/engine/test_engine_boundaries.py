"""Engine boundaries for the mobile backend, checked by reading imports (no code is executed).

Ported from backend_legacy/tests/test_architecture.py and tightened for the new package:

- engine/ imports only an explicit set of standard-library modules, pydantic and itself:
  no AI, database, API, network, clock or Applink code.
- no module outside engine/ reaches the engine entry point yet. The confirmed-input compute
  boundary is added to ``COMPUTE_BOUNDARY`` when that contract lands (see
  docs/appquest/proposals/EN-08-financial-result-contract.md).
- no module imports an AI provider SDK until the agent/llm.py boundary is ported.
"""

import ast
from pathlib import Path

PKG = Path(__file__).resolve().parents[2] / "orderfit_mobile"
ENGINE = PKG / "engine"

# Exactly what the engine uses (unchanged by EN-07). Anything else (os, time, random, socket, http, urllib,
# subprocess, sqlite3, asyncio, uuid ...) needs a reviewed reason.
ENGINE_ALLOWED_STDLIB = {
    "__future__",
    "copy",
    "dataclasses",
    "datetime",
    "decimal",
    "hashlib",
    "json",
    "typing",
}
ENGINE_ALLOWED_THIRD_PARTY = {"pydantic", "pydantic_core"}
AI_SDKS = {"anthropic", "openai", "langchain_anthropic", "langchain_openai", "google"}
COMPUTE_BOUNDARY: set[Path] = set()


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                names.add("." * node.level + (node.module or ""))
            elif node.module:
                names.add(node.module)
    return names


def _engine_files() -> list[Path]:
    files = sorted(ENGINE.rglob("*.py"))
    assert files, "engine package not found"
    return files


def test_engine_imports_only_allowed_modules_and_itself():
    offenders = []
    for path in _engine_files():
        for name in _imports(path):
            top = name.split(".")[0]
            if name.startswith("orderfit_mobile.engine"):
                continue
            if top in ENGINE_ALLOWED_STDLIB or top in ENGINE_ALLOWED_THIRD_PARTY:
                continue
            offenders.append(f"{path.relative_to(PKG)}: {name}")
    assert not offenders, "engine/ must stay pure:\n" + "\n".join(offenders)


def test_engine_never_imports_other_backend_layers():
    """Applink, API, config, storage, workflow and AI code stay outside the engine."""
    offenders = [
        f"{path.relative_to(PKG)}: {name}"
        for path in _engine_files()
        for name in _imports(path)
        if (name.startswith("orderfit_mobile.") and not name.startswith("orderfit_mobile.engine"))
        or name.startswith(".")
    ]
    assert not offenders, "engine/ must not import other backend layers:\n" + "\n".join(offenders)


def test_engine_reads_no_clock_environment_or_randomness():
    banned_calls = {"now", "today", "utcnow", "getenv", "urandom", "time_ns"}
    offenders = []
    for path in _engine_files():
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Attribute) and node.attr in banned_calls:
                offenders.append(f"{path.relative_to(PKG)}:{node.lineno} .{node.attr}")
            if isinstance(node, ast.Name) and node.id == "environ":
                offenders.append(f"{path.relative_to(PKG)}:{node.lineno} environ")
    assert not offenders, "engine/ must be deterministic:\n" + "\n".join(offenders)


def _engine_entry_offenders(tree) -> list[str]:
    """Every spelling that reaches the engine entry point: analyse, calculate or the module."""
    found = []
    entry = {"orderfit_mobile.engine", "orderfit_mobile.engine.analyse"}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level == 0:
            names = {alias.name for alias in node.names}
            if node.module in entry and names & {"analyse", "calculate", "*"}:
                found.append(f"from {node.module} import {sorted(names)}")
            elif node.module == "orderfit_mobile" and "engine" in names:
                found.append("from orderfit_mobile import engine")
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name in entry:
                    found.append(f"import {alias.name}")
    return found


def test_only_the_compute_boundary_calls_engine_analyse():
    offenders = []
    for path in PKG.rglob("*.py"):
        if path in COMPUTE_BOUNDARY or path.is_relative_to(ENGINE):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        offenders += [f"{path.relative_to(PKG)}: {why}" for why in _engine_entry_offenders(tree)]
    assert not offenders, "only the compute boundary may reach analyse:\n" + "\n".join(offenders)


def test_entry_point_detector_catches_every_import_spelling():
    for source in (
        "import orderfit_mobile.engine\norderfit_mobile.engine.analyse(x)",
        "import orderfit_mobile.engine.analyse as m",
        "from orderfit_mobile.engine.analyse import calculate",
        "from orderfit_mobile.engine import analyse",
        "from orderfit_mobile.engine import *",
        "from orderfit_mobile import engine",
    ):
        assert _engine_entry_offenders(ast.parse(source)), source
    assert not _engine_entry_offenders(
        ast.parse("from orderfit_mobile.engine.models import Result")
    )


def test_no_module_imports_an_ai_sdk_yet():
    offenders = []
    for path in PKG.rglob("*.py"):
        for name in _imports(path):
            if name.split(".")[0] in AI_SDKS:
                offenders.append(f"{path.relative_to(PKG)}: {name}")
    assert not offenders, "AI SDKs belong in a future agent/llm.py only:\n" + "\n".join(offenders)
