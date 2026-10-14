# Security policy

## Reporting a vulnerability

Please **do not open a public issue** for security problems. On GitHub, open the repository's **Security** tab and choose **Report a vulnerability** (private vulnerability reporting). Include steps to reproduce, the version (`/api/health`), and the impact you expect.

Never include real broker API keys, tokens or account details in a report. Use redacted values.

You can expect an acknowledgement within 7 days. We will agree on a disclosure date with you once a fix is ready.

## Supported versions

Only the latest released version receives security fixes.

## Security model (what the app promises)

- The server listens on **127.0.0.1** by default. The Docker stack publishes its single port on `127.0.0.1` only, and CI fails if the committed compose files publish anything else.
- LAN access is **opt-in** (`server.lan_access: true` plus `OMF_LAN_PASSWORD`). It is plain HTTP and meant for trusted home networks only.
- Broker API keys and tokens are stored only on your machine (`.env`, `var/tokens.json`) and are sent only to the broker's official API hosts.
- No telemetry. The app makes no network calls except to your broker and to the public NSE file used for the F&O ban list.
- The containers run as non-root users.

## In scope

Token leakage (logs, API responses, error pages), any way to reach the API from another machine while LAN access is off, LAN password bypass, path traversal through replay dates or file names, injection through config or recorded files, and dependency vulnerabilities with a realistic exploit path.

## Out of scope

Vulnerabilities in the broker's own services, attacks that need an already-compromised local machine, and denial of service by the local user.
