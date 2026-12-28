# ClauseLens repository instructions

## Project Overview

ClauseLens is a single-document contract red-flag auditor, built for the
GeeksforGeeks × OpenAI Build with Codex one-month challenge.

- Tier 1 (Deep, tested support): `rental_agreement` and `job_offer`, with dedicated
  playbooks and synthetic golden fixtures.
- Tier 2 (Universal fallback): `general_agreement`, covering freelance contracts,
  NDAs, SaaS terms, and other plain-text agreements using universal red-flag rules.
  This coverage is narrower than a specialist review of those agreement types.

Days 1–2 cover understanding, planning, fixtures, and the initial scaffold only.
The Tier 1 fixtures define acceptance targets; auditor implementation and deep
coverage testing remain future work.

## Stack and commands

- Python 3.12+, managed with uv.
- FastAPI, Pydantic v2, SQLAlchemy 2.0, and structlog JSON logging.
- PostgreSQL with pgvector and Redis; connection settings belong in environment
  variables. The current scaffold does not connect to either service.
- Install dependencies: `uv sync`.
- Run locally: `uv run uvicorn app.main:app --reload`.
- Test: `uv run pytest`.
- Lint: `uv run ruff check .`.

## Engineering rules

- Keep HTTP routers in `app/api/`, business services in `app/services/`, shared
  configuration in `app/core/`, and Pydantic schemas in `app/schemas/`.
- Keep deterministic rule checks separate from LLM extraction. Do not implement
  document processing, new API endpoints, database models, or LLM integration
  during the Day 2 Understand & Plan work.
- Design the evaluator so adding a new contract type requires only a JSON
  playbook file, without rewriting the core evaluation pipeline. Discover
  playbooks by document type and use a shared declarative rule contract; avoid
  contract-type branches in routers or services. Add golden fixtures to validate
  new coverage. The v1 playbook is design data, not an executable rule engine.
- Never hardcode secrets or PII. Do not log document contents, request bodies,
  query strings, credentials, or personal data.
- Use synthetic, anonymized fixtures only in `fixtures/synthetic_contracts/`.
- Use feature branches and pull requests. Request `@codex review` before merging.
- Log model and reasoning effort decisions, with rationale and commit/PR links,
  in `docs/codex_evidence_log.md` for each lifecycle stage. If runtime metadata is
  unavailable, record that explicitly rather than guessing.
- Run tests and Ruff before proposing changes. Keep changes small and scoped.
