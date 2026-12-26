# ClauseLens repository instructions

## Project

ClauseLens is a single-document rental agreement and job offer red-flag auditor,
built for the GeeksforGeeks × OpenAI Build with Codex one-month challenge.
Day 1 covers understanding, planning, and the initial scaffold only.

## Stack and commands

- Python 3.12+, managed with uv.
- FastAPI, Pydantic v2, SQLAlchemy 2.0, and structlog JSON logging.
- PostgreSQL with pgvector and Redis; connection settings belong in environment
  variables. Day 1 does not connect to either service.
- Install dependencies: `uv sync`.
- Run locally: `uv run uvicorn app.main:app --reload`.
- Test: `uv run pytest`.
- Lint: `uv run ruff check .`.

## Engineering rules

- Keep HTTP routers in `app/api/`, business services in `app/services/`, shared
  configuration in `app/core/`, and Pydantic schemas in `app/schemas/`.
- Keep deterministic rule checks separate from LLM extraction. Do not implement
  document processing or auditing logic as part of the initial scaffold.
- Never hardcode secrets or PII. Do not log document contents, request bodies,
  query strings, credentials, or personal data.
- Use synthetic, anonymized fixtures only in `fixtures/synthetic_contracts/`.
- Use feature branches and pull requests. Request `@codex review` before merging.
- Log model and reasoning effort decisions, with rationale and commit/PR links,
  in `docs/codex_evidence_log.md` for each lifecycle stage. If runtime metadata is
  unavailable, record that explicitly rather than guessing.
- Run tests and Ruff before proposing changes. Keep changes small and scoped.
