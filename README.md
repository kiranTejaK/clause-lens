# ClauseLens

ClauseLens is a planned single-document red-flag auditor for rental agreements
and job offers, built for the GeeksforGeeks × OpenAI **Build with Codex**
one-month challenge.

Important terms can be hard to spot in dense agreements. ClauseLens aims to
extract relevant clauses and apply transparent, deterministic checks to help
people understand potential concerns. It is intended as an informational aid.

This Day 1 scaffold contains a health endpoint and development tooling.
Document extraction, rule checks, persistence, and LLM integration are planned.

## Planned lifecycle

- [x] **Understand** — Define the problem and single-document scope.
- [x] **Plan** — Choose the stack and establish repository conventions.
- [ ] **Build** — Add extraction and separate deterministic rule checks.
- [ ] **Test** — Validate behavior using synthetic, anonymized fixtures.
- [ ] **Review** — Open feature-branch PRs and request `@codex review`.
- [ ] **Document** — Explain behavior, limitations, and lifecycle evidence.
- [ ] **Ship** — Prepare a reproducible deployment.
- [ ] **Automate** — Add CI checks and repeatable evaluation.

## Local setup

Prerequisites: Python 3.12+ and uv.

```powershell
uv sync
Copy-Item .env.example .env
uv run uvicorn app.main:app --reload
```

`GET http://127.0.0.1:8000/health` returns
`{"status": "ok", "service": "clauselens"}`.

```powershell
uv run ruff check .
uv run pytest
```

The `.env.example` file reserves settings for PostgreSQL with pgvector and Redis.
The scaffold does not load `.env`, open database connections, or require these
services to run. Environment loading, SQLAlchemy models, migrations, and service
provisioning will be added in later stages.

See [AGENTS.md](AGENTS.md) for engineering conventions and
[the evidence log](docs/codex_evidence_log.md) for Codex lifecycle decisions.
