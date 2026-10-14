"""Build data/sectors.csv from the NSE Nifty 500 constituent list.

1. Download the Nifty 500 constituents CSV from niftyindices.com
   (at the time of writing: https://niftyindices.com/IndexConstituent/ind_nifty500list.csv;
   verify the URL and that the file still has "Symbol" and "Industry" columns).
2. From the repo root:
       uv run --project backend python scripts/build_sectors.py --input ~/Downloads/ind_nifty500list.csv
3. F&O stocks that are not in the Nifty 500 show as "Unclassified": add them to
   data/sector_overrides.csv and re-run.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from omf.config.loader import repo_root
from omf.reference.sectors import build_sector_rows, write_sector_csv


def main(argv: list[str] | None = None) -> int:
    data = repo_root() / "data"
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", type=Path, required=True, help="path to the downloaded Nifty 500 CSV")
    parser.add_argument("--overrides", type=Path, default=data / "sector_overrides.csv")
    parser.add_argument("--output", type=Path, default=data / "sectors.csv")
    args = parser.parse_args(argv)

    rows = build_sector_rows(args.input, args.overrides)
    write_sector_csv(args.output, rows)
    print(f"Wrote {len(rows)} rows to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
