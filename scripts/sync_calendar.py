"""Fill config/calendar.yaml for one year from the Upstox market-holidays API.

Usage (from the repo root):
    uv run --project backend python scripts/sync_calendar.py --year 2026 --dry-run
    uv run --project backend python scripts/sync_calendar.py --year 2026

Needs UPSTOX_ANALYTICS_TOKEN in .env. Re-running replaces that year's block (other years are kept).
"""

from __future__ import annotations

import argparse
import sys

import httpx

from omf.config.loader import load_config, load_env
from omf.market_calendar.sync import UPSTOX_HOLIDAYS_URL, parse_upstox_holidays, render_calendar_yaml
from omf.timeutil import now_ist


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--year", type=int, default=now_ist().year)
    parser.add_argument("--dry-run", action="store_true", help="print the new calendar.yaml instead of writing")
    args = parser.parse_args(argv)

    env = load_env()
    if env.upstox_analytics_token is None:
        print("UPSTOX_ANALYTICS_TOKEN is not set in .env (see docs/setup/upstox.md).", file=sys.stderr)
        return 2
    token = env.upstox_analytics_token.get_secret_value()
    response = httpx.get(
        UPSTOX_HOLIDAYS_URL,
        headers={"Accept": "application/json", "Authorization": f"Bearer {token}"},
        timeout=20.0,
    )
    response.raise_for_status()

    cfg = load_config(env=env)
    year_calendar = parse_upstox_holidays(response.json(), args.year, cfg.calendar.default_session)
    if not year_calendar.holidays and not year_calendar.special_sessions:
        print(f"No entries for {args.year} in the API response; calendar.yaml left unchanged.", file=sys.stderr)
        return 1
    text = render_calendar_yaml(cfg.calendar, args.year, year_calendar)
    if args.dry_run:
        print(text)
        return 0
    path = cfg.config_dir / "calendar.yaml"
    path.write_text(text, encoding="utf-8")
    print(
        f"Wrote {len(year_calendar.holidays)} holidays and {len(year_calendar.special_sessions)} "
        f"special sessions for {args.year} to {path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
