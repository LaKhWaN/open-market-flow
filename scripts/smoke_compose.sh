#!/usr/bin/env bash
# Boot the full stack with the fake broker and check what a first-time user hits:
# health, first snapshot, live SSE stream through nginx, SPA deep links, API 404s, loopback binding.
# Usage: scripts/smoke_compose.sh        (KEEP_UP=1 leaves the stack running)
set -euo pipefail

cd "$(dirname "$0")/.."
PORT="${OMF_PORT:-8000}"
BASE="http://127.0.0.1:${PORT}"
COMPOSE=(docker compose -p omf-smoke -f docker-compose.yml -f compose.fake.yaml)
WORK="$(mktemp -d)"

export OMF_UID="${OMF_UID:-$(id -u)}"
export OMF_GID="${OMF_GID:-$(id -g)}"

cleanup() {
  if [[ "${KEEP_UP:-0}" != "1" ]]; then
    "${COMPOSE[@]}" down --remove-orphans >/dev/null 2>&1 || true
  fi
  rm -rf "$WORK"
}
trap cleanup EXIT

fail() {
  echo "SMOKE FAIL: $*" >&2
  "${COMPOSE[@]}" logs --no-color --tail 200 >&2 || true
  exit 1
}

mkdir -p var-fake

echo "==> building and starting the stack (fake broker)"
"${COMPOSE[@]}" up -d --build --wait --wait-timeout 300 || fail "stack did not become healthy"

echo "==> published port is loopback-only"
published="$("${COMPOSE[@]}" port frontend 8080)"
[[ "$published" == 127.0.0.1:* ]] || fail "frontend published on '$published', expected 127.0.0.1:*"

echo "==> GET /api/health"
curl -fsS "$BASE/api/health" -o "$WORK/health.json" || fail "health request failed"
python3 - "$WORK/health.json" <<'PY' || fail "unexpected health body: $(cat "$WORK/health.json")"
import json, sys
body = json.load(open(sys.argv[1]))
assert body.get("ok") is True, body
assert isinstance(body.get("version"), str) and body["version"], body
PY

echo "==> GET /api/snapshot (waiting up to 150 s for the first finished minute)"
code=000
for _ in $(seq 1 150); do
  code="$(curl -s -o "$WORK/snapshot.json" -w '%{http_code}' "$BASE/api/snapshot?source=live" || echo 000)"
  [[ "$code" == "200" ]] && break
  sleep 1
done
[[ "$code" == "200" ]] || fail "snapshot never returned 200 (last status $code)"
python3 - "$WORK/snapshot.json" <<'PY' || fail "snapshot JSON missing required fields"
import json, sys
snap = json.load(open(sys.argv[1]))
for key in ("as_of", "mode", "breadth", "bullish", "bearish", "map", "sectors"):
    assert key in snap, f"missing {key}"
assert snap["mode"] == "live", snap["mode"]
assert isinstance(snap["bullish"], list) and isinstance(snap["bearish"], list)
assert len(snap["map"]) > 0, "fake universe produced an empty map"
PY

echo "==> GET /api/stream (expect an SSE event within 20 s, unbuffered through nginx)"
curl -sN --max-time 20 -D "$WORK/sse_headers.txt" -o "$WORK/sse.txt" \
  -H 'Accept: text/event-stream' "$BASE/api/stream?source=live" || true
grep -qi '^content-type: text/event-stream' "$WORK/sse_headers.txt" \
  || fail "stream content-type is not text/event-stream: $(cat "$WORK/sse_headers.txt")"
grep -Eq '^event: (snapshot|status|heartbeat)' "$WORK/sse.txt" \
  || fail "no SSE event arrived within 20 s (proxy buffering?)"

echo "==> GET /settings, /replay and /stats (SPA deep links)"
for path in /settings /replay /stats; do
  curl -fsS "$BASE$path" -o "$WORK/page.html" || fail "$path did not return 200"
  grep -q 'id="root"' "$WORK/page.html" || fail "$path did not serve the app shell"
done

echo "==> unknown API path returns 404, not the app shell"
code="$(curl -s -o /dev/null -w '%{http_code}' "$BASE/api/does-not-exist")"
[[ "$code" == "404" ]] || fail "unknown API path returned $code, expected 404"

echo "SMOKE OK"
