"""Architecture rules for agent/, checked by reading imports (no code is executed)."""

import ast
from pathlib import Path

PKG = Path(__file__).resolve().parents[2] / "orderfit_mobile"
AGENT = PKG / "agent"
FORBIDDEN = (
    "orderfit_mobile.applink",
    "orderfit_mobile.api",
    "orderfit_mobile.store",
    "sqlalchemy",
    "psycopg",
    "fastapi",
    "openai",
    "anthropic",
    "requests",
    "httpx",
)


def _imports(path):
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def test_agent_never_imports_applink_api_database_or_sdks():
    offenders = [
        f"{p.name}: {n}"
        for p in AGENT.rglob("*.py")
        for n in _imports(p)
        if n.startswith(FORBIDDEN)
    ]
    assert not offenders


def test_only_llm_and_the_cli_build_providers_and_only_whatif_reaches_the_service():
    for path in AGENT.rglob("*.py"):
        names = _imports(path)
        if "orderfit_mobile.agent.provider" in names:
            assert path.name in {"llm.py", "whatif.py", "cli.py"}, path.name
        if any(n.startswith("orderfit_mobile.services") for n in names):
            assert path.name == "whatif.py", path.name


def test_no_other_package_imports_the_agent_internals():
    for path in PKG.rglob("*.py"):
        if path.is_relative_to(AGENT):
            continue
        for name in _imports(path):
            assert not name.startswith("orderfit_mobile.agent."), f"{path}: {name}"
