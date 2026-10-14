#!/usr/bin/env python3
"""Print one version's section from CHANGELOG.md (Keep a Changelog format).

Usage: python3 scripts/changelog_section.py 0.1.0 [--file CHANGELOG.md]
Exit 1 if the version is missing or its section is empty — the release workflow relies on this.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

HEADING = re.compile(r"^## \[(?P<version>[^\]]+)\]")


def extract_section(text: str, version: str) -> str:
    lines = text.splitlines()
    start: int | None = None
    for index, line in enumerate(lines):
        match = HEADING.match(line)
        if match and match.group("version") == version:
            start = index + 1
            break
    if start is None:
        raise KeyError(version)
    end = len(lines)
    for index in range(start, len(lines)):
        if HEADING.match(lines[index]):
            end = index
            break
    body = "\n".join(lines[start:end]).strip()
    if not body:
        raise ValueError(f"section {version} is empty")
    return body + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version")
    parser.add_argument("--file", default=str(Path(__file__).resolve().parents[1] / "CHANGELOG.md"))
    args = parser.parse_args()
    version = args.version[1:] if args.version.startswith("v") else args.version
    try:
        sys.stdout.write(extract_section(Path(args.file).read_text(encoding="utf-8"), version))
    except KeyError:
        print(f"error: no '## [{version}]' section in {args.file}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
