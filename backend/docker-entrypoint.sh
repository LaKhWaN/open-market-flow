#!/bin/sh
# Preflight for the backend container: fail fast with an actionable message
# when the bind-mounted data directory is not writable by the container user.
set -eu

if ! touch /app/var/.omf-write-test 2>/dev/null; then
  echo "ERROR: /app/var (./var on the host) is not writable by uid $(id -u)." >&2
  echo "Fix: on Linux add OMF_UID=$(id -u) and OMF_GID=$(id -g) to .env (use your host values: run 'id -u' and 'id -g')," >&2
  echo "     or run: sudo chown -R 10001:10001 ./var" >&2
  exit 78
fi
rm -f /app/var/.omf-write-test

exec "$@"
