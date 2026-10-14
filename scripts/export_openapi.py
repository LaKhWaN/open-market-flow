"""Export the API's OpenAPI schema to frontend/openapi.json (Plan 05 generates TypeScript types from it).

Usage (from backend/):
    uv run python ../scripts/export_openapi.py            # write
    uv run python ../scripts/export_openapi.py --check    # CI: fail if the committed file is stale
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from omf.api.app import create_app
from omf.config.loader import EnvSettings, default_config_dir, load_config, repo_root

DEFAULT_OUTPUT = repo_root() / "frontend" / "openapi.json"


def build_openapi() -> dict[str, Any]:
    env = EnvSettings(omf_broker="fake")
    cfg = load_config(default_config_dir(), env=env)
    app = create_app(cfg, env, start_live=False, frontend_dist=Path("/nonexistent"))
    return app.openapi()


def render() -> str:
    return json.dumps(build_openapi(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="exit 1 if the output file is out of date")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    text = render()
    if args.check:
        current = args.output.read_text(encoding="utf-8") if args.output.is_file() else ""
        if current != text:
            print(f"{args.output} is out of date. Run: uv run python ../scripts/export_openapi.py", file=sys.stderr)
            return 1
        print(f"{args.output} is up to date")
        return 0
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(text, encoding="utf-8")
    try:
        print(args.output.relative_to(repo_root()))
    except ValueError:
        print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
