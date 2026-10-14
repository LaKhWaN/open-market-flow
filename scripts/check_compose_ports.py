#!/usr/bin/env python3
"""Fail if any port published by the compose config binds to anything but 127.0.0.1.

Usage: docker compose -f docker-compose.yml config --format json | python3 scripts/check_compose_ports.py
LAN access is opt-in (spec §9.3); the committed defaults must stay loopback-only.
"""
from __future__ import annotations

import json
import sys

LOOPBACK = "127.0.0.1"


def find_violations(config: dict[str, object]) -> list[str]:
    services = config.get("services") or {}
    assert isinstance(services, dict)
    violations: list[str] = []
    for name, service in sorted(services.items()):
        for port in (service or {}).get("ports") or []:
            host_ip = port.get("host_ip") if isinstance(port, dict) else None
            if host_ip != LOOPBACK:
                violations.append(f"{name}: {port!r}")
    return violations


def main() -> int:
    violations = find_violations(json.load(sys.stdin))
    if violations:
        print(f"ERROR: published ports must bind to {LOOPBACK} (LAN access is opt-in):")
        for v in violations:
            print(f"  {v}")
        return 1
    print("compose ports: OK (loopback only)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
