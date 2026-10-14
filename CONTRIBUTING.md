# Contributing to Open Market Flow

Thanks for helping. This project's value is **transparent, testable, point-in-time-correct rules**. Every contribution has to keep those three properties.

## Ground rules

1. **No market data in the repository, ever.** That means no recordings, Parquet/DuckDB files, broker API responses, or exported prices. **Test fixtures are synthetic**: hand-built candle sequences with synthetic instrument keys such as `NSE_EQ|SYN000000001`. `scripts/guard_repo.sh` runs in CI and fails the build otherwise.
2. **No secrets.** `.env` and `var/` are gitignored. Never paste tokens into issues or PRs.
3. **Neutral wording.** UI text, generated explanations and docs must never use "buy", "sell", "target", "sure-shot", "recommendation" or "institutional money is here". Use *reference level*, *invalidation level*, *zone*, *setup*. Tests scan the explanation generator, the methodology template and the UI strings.
4. **Point-in-time correctness.** At minute *t* the engine uses only data up to *t*. Any engine change must keep the **no-lookahead** and **determinism** tests green.
5. **Never invent API fields.** Every broker endpoint, field and limit you use must come from the broker's current official documentation. Link the page in your PR.

## Development setup (without Docker)

Requirements: Python 3.12, [uv](https://docs.astral.sh/uv/), Node 22, npm.

```bash
# backend
cd backend
uv sync
OMF_BROKER=fake uv run omf serve            # http://127.0.0.1:8000/api/health

# frontend (second terminal)
cd frontend
npm ci
npm run dev                                 # Vite dev server; proxies /api to the backend
```

`OMF_BROKER=fake` runs everything on deterministic synthetic data, so no broker account is needed for most work.

## Tests and checks

Run everything CI runs before opening a PR:

```bash
# backend
cd backend
uv run ruff check .
uv run ruff format --check .
uv run mypy --strict src/omf
uv run pytest

# frontend
cd ../frontend
npm run lint
npm run typecheck
npm test

# repository guards, docs checks, compose
cd ..
bash scripts/guard_repo.sh
uv run --project backend pytest scripts/tests -q
bash scripts/smoke_compose.sh               # needs Docker
```

## Changing scoring rules or parameters

- Rules live in `backend/src/omf/engine/` as pure functions; parameters live in `config/scoring.yaml`.
- Write a failing test with a **synthetic** candle sequence first (see `backend/tests/fixtures/synthetic.py`), then change the rule.
- Regenerate the methodology document. CI fails if `docs/methodology.md` doesn't match the generator output:

  ```bash
  cd backend && uv run omf methodology
  ```

  Run `uv run omf methodology --help` for the output options, and commit the regenerated `docs/methodology.md`.
- Explain in the PR what changes for users: which stocks would rank differently, and why.

## Adding a broker adapter

1. Read the broker's **current official** API documentation. Check that market data is free and licensed for personal use, and find the websocket instrument limits and the rate limits.
2. Implement the `MarketDataAdapter` protocol from `backend/src/omf/adapters/base.py` in `backend/src/omf/adapters/<broker>/`. It must output the normalised `Instrument`, `Tick` and `Candle` models from `backend/src/omf/models.py`. IST-aware timestamps are required; candle `ts` is the bucket start.
3. Test with synthetic payloads shaped like the documented responses (HTTP mocked with `respx`). Never use captured real responses.
4. Register the broker name for `broker.name` in `config/app.yaml`, and add `docs/setup/<broker>.md` written the same way as `docs/setup/upstox.md`, with official links and a verification date.

## Pull requests

- Keep PRs focused, and use [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`, `test:`, `build:`, `ci:`).
- Fill in the PR template checklist. Add a line under `## [Unreleased]` in `CHANGELOG.md` for any user-visible change.
- By contributing you agree that your contribution is licensed under the Apache License 2.0.
