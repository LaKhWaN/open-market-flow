import importlib.util
import sys
from pathlib import Path
from types import ModuleType

from omf.config.loader import repo_root

EXPECTED_PATHS = {
    "/api/health": {"get"},
    "/api/status": {"get"},
    "/api/snapshot": {"get"},
    "/api/stocks/{symbol}": {"get"},
    "/api/universe": {"get"},
    "/api/stream": {"get"},
    "/api/methodology": {"get"},
    "/api/replay/sessions": {"get"},
    "/api/replay/start": {"post"},
    "/api/replay/control": {"post"},
    "/api/broker/status": {"get"},
    "/api/broker/token": {"post"},
    "/api/broker/login": {"get"},
    "/api/broker/callback": {"get"},
}
EXPECTED_SCHEMAS = {
    "MarketSnapshot",
    "StockDetail",
    "StatusOut",
    "ReplayState",
    "AuthStatusOut",
    "UniverseOut",
    "MethodologyOut",
    "RecordingSessionOut",
    "BoardRow",
    "OrderBlock",
    "LiquidityLevel",
    "Quality",
}


def load_script() -> ModuleType:
    path = repo_root() / "scripts" / "export_openapi.py"
    spec = importlib.util.spec_from_file_location("export_openapi", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["export_openapi"] = module
    spec.loader.exec_module(module)
    return module


def test_schema_has_every_contract_route() -> None:
    schema = load_script().build_openapi()
    for path, methods in EXPECTED_PATHS.items():
        assert path in schema["paths"], path
        assert methods <= set(schema["paths"][path]), path
    assert EXPECTED_SCHEMAS <= set(schema["components"]["schemas"])
    assert not any(p.startswith("/{") for p in schema["paths"])  # SPA catch-all stays out of the schema


def test_check_mode_detects_drift(tmp_path: Path) -> None:
    module = load_script()
    out = tmp_path / "openapi.json"
    assert module.main(["--output", str(out)]) == 0
    assert module.main(["--check", "--output", str(out)]) == 0
    out.write_text("{}\n", encoding="utf-8")
    assert module.main(["--check", "--output", str(out)]) == 1
