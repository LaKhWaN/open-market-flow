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

1. Copy `backend/src/omf/adapters/_template/` (a skeleton of the `MarketDataAdapter` protocol) to
   `backend/src/omf/adapters/<broker>/` and follow the steps in its `adapter.py` docstring.
2. Write down every endpoint, field and limit you rely on, with links to the broker's official docs, in
   `docs/setup/broker-research.md`. Do not rely on blog posts or memory.
3. Add `backend/tests/adapters/test_<broker>_conformance.py` that runs `ALL_CHECKS` from
   `backend/tests/adapters/conformance.py` against your adapter with **synthetic** responses.
   `test_upstox_conformance.py` is the worked example. The suite must pass unchanged.
4. Add a setup guide `docs/setup/<broker>.md` in the style of `docs/setup/upstox.md`.
5. Market data from broker APIs is for personal use. Never add code that shares it with other people.

## Pull requests

- Keep PRs focused, and use [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`, `test:`, `build:`, `ci:`).
- Fill in the PR template checklist. Add a line under `## [Unreleased]` in `CHANGELOG.md` for any user-visible change.
- By contributing you agree that your contribution is licensed under the Apache License 2.0.
