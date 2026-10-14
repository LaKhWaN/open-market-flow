## What and why

<!-- One or two sentences. Link the issue if there is one. -->

## How it was tested

<!-- Commands you ran and what you checked by hand (fake broker / replay). -->

## Checklist

- [ ] No market data committed (no recordings, Parquet/DuckDB files, broker responses, real instrument keys in fixtures); test fixtures are synthetic.
- [ ] No API keys, tokens or `.env` committed.
- [ ] Neutral wording in UI, explanations and docs (no buy/sell/target/recommendation language).
- [ ] If a scoring rule or `config/scoring.yaml` changed: `docs/methodology.md` regenerated, and no-lookahead and determinism tests pass.
- [ ] Any broker API endpoint or field used is verified against the broker's current official docs (link below).
- [ ] `CHANGELOG.md` updated under `## [Unreleased]` for user-visible changes.
