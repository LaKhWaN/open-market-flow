#!/usr/bin/env bash
# Repository guard: market data, runtime state and secrets must never be tracked,
# and test fixtures must be synthetic (no real-looking NSE ISIN instrument keys).
# Spec §9.1 / §9.3. Exit 0 = clean, 1 = violations (listed on stdout).
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"
status=0

bad_files="$(git ls-files | grep -E '(\.parquet$|\.duckdb$|\.duckdb\.wal$|^var/|^var-fake/|(^|/)\.env$|(^|/)tokens\.json$)' || true)"
if [[ -n "$bad_files" ]]; then
  echo "ERROR: runtime data, market data or secrets are tracked by git:"
  echo "$bad_files" | sed 's/^/  /'
  echo "Remove them with 'git rm --cached <path>' (they are gitignored for a reason)."
  status=1
fi

fixture_hits="$(git grep -nE 'NSE_EQ[|]INE[0-9A-Z]{9}' -- 'backend/tests/fixtures' || true)"
if [[ -n "$fixture_hits" ]]; then
  echo "ERROR: test fixtures contain real-looking NSE instrument keys (fixtures must be synthetic):"
  echo "$fixture_hits" | sed 's/^/  /'
  echo "Use synthetic keys such as 'NSE_EQ|SYN000000001'."
  status=1
fi

if [[ "$status" -eq 0 ]]; then
  echo "guard_repo: OK"
fi
exit "$status"
