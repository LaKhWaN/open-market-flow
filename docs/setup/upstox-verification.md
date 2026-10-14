# Upstox verification log

Facts checked against the official Upstox developer documentation while building the adapter.
Re-check before relying on them; the docs change.

| Item | Checked on | Result | Source URL |
|---|---|---|---|
| Authorize dialog query params: `client_id`, `redirect_uri`, `response_type=code`, optional `state` | 2026-10-14 | Confirmed | https://upstox.com/developer/api-documentation/authentication/ |
| Token endpoint form fields: `code`, `client_id`, `client_secret`, `redirect_uri`, `grant_type=authorization_code` | 2026-10-14 | Confirmed | https://upstox.com/developer/api-documentation/get-token/ |
| Token response: `access_token` (and `extended_token`) shown at top level of the sample; code accepts top level or under `data` | 2026-10-14 | Confirmed (top level in sample) | https://upstox.com/developer/api-documentation/get-token/ |
| Access token validity: until 03:30 IST the following day | 2026-10-14 | Confirmed | https://upstox.com/developer/api-documentation/get-token/ |
