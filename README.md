# ClauseLens

ClauseLens is a planned single-document red-flag auditor for rental agreements
and job offers, built for the GeeksforGeeks × OpenAI **Build with Codex**
one-month challenge.

Important terms can be hard to spot in dense agreements. ClauseLens aims to
extract relevant clauses and apply transparent, deterministic checks to help
people understand potential concerns. It is intended as an informational aid.

The Day 6 API accepts UTF-8 text and text-based PDF uploads, runs the deterministic
audit engine, and persists results through SQLAlchemy. Tier 1 covers rental
agreements and job offers; a general-agreement playbook provides Tier 2 fallback.
Docker Compose provides PostgreSQL with pgvector; Alembic manages the schema.
Retrieval augmentation, vector generation, and LLM integration remain planned.
Current matching is a limited heuristic, not a legal assessment.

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

Prerequisites: Python 3.12+ and uv; Docker Compose for the local PostgreSQL API.
Docker is not required for tests.

```powershell
uv sync
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Edit `.env` before starting services: set a local `POSTGRES_PASSWORD` and put the
same password, URL-encoded, into `DATABASE_URL`. Keep the database name, user, and
port consistent with `POSTGRES_DB`, `POSTGRES_USER`, and `POSTGRES_PORT`.
`.env.example` deliberately contains no usable password. Existing `.env` files
need the new `POSTGRES_*` fields added; never commit local credentials.

```powershell
docker compose up -d --wait
uv run alembic upgrade head
uv run python -m app.services.seed
uv run uvicorn app.main:app --reload
```

`--wait` waits for the `pg_isready` healthcheck. If using `docker compose up -d`,
wait for `docker compose ps` to show a healthy database before running Alembic.
The initial migration enables `vector` on PostgreSQL and creates all four tables.
The named volume retains data across container restarts. No tables are created
at application import/startup. Seed commands can be repeated: they upsert rule
metadata without creating duplicate IDs. Saves also seed current metadata in
their transaction; runtime matching conditions still come from JSON playbooks.

`GET http://127.0.0.1:8000/health` returns
`{"status": "ok", "service": "clauselens"}`.

Upload one synthetic agreement and use the returned `id` to retrieve its result:

```powershell
curl.exe -F "file=@fixtures/synthetic_contracts/rental_agreement_sample.txt" http://127.0.0.1:8000/api/v1/documents/audit
curl.exe http://127.0.0.1:8000/api/v1/documents/<document_id>
```

POST returns HTTP 200 with the completed audit. Add form field
`document_type_override` to select a registered playbook type. GET returns the
same stored result, or 404 when the UUID is absent. Invalid uploads/overrides and
malformed UUIDs return 422. Uploads are limited to 5 MiB and PDFs to 100 pages;
every PDF page must contain readable text. Image-only, mixed text/blank-image,
encrypted, and corrupt PDFs are rejected; OCR is not included.

The default API repository persists to `DATABASE_URL`; results survive application
restarts. Identical extracted text uses the engine's existing content-derived ID;
another upload replaces that audit and its children in one transaction. This is
a local development API without authentication or document ownership yet.
Unavailable storage returns a safe 503 without SQL diagnostics.

`AuditRepository` exposes `save_audit(result, raw_text, clauses)` and
`get_audit(document_id)`. Tests override `get_audit_repository` from
`app.api.dependencies` with the Day 5 in-memory adapter or a SQLite-backed
repository. Default API POST/GET requests need a migrated database, while `/health`,
the offline engine, and pytest require no live PostgreSQL or Redis.

```powershell
uv run ruff check .
uv run pytest
```

`app.core.config.Settings` loads `DATABASE_URL`, `REDIS_URL`, `APP_ENV`, and
`LOG_LEVEL` from `.env`; process environment variables take precedence. Defaults
use passwordless local service URLs, local mode, and INFO logging. Connection
URLs are redacted in settings representations. `LOG_LEVEL` is reserved config;
it is not yet wired into the Day 1 health app's logging setup.

Importing the database module constructs an engine and session factory without
connecting or creating tables. No service provisioning or migrations run
automatically. Tests use in-memory SQLite and require no running PostgreSQL or
Redis. SQLite substitutes JSON for the nullable vector placeholder; production
PostgreSQL uses pgvector, enabled by the initial migration. Embeddings remain null;
no embedding model or generation calls are included.

`chunk_contract_text` uses zero-based Unicode character offsets with exclusive
ends. Each chunk's text includes its heading and separator whitespace exactly as
found in the input. Empty input returns no chunks; unheaded text falls back to
paragraph splitting. It does not normalize whitespace or parse PDF layout.

For offline use, import `audit_contract_text` from `app.services.matcher` and pass
a filename and raw text; an optional `document_type_override` selects one of the
registered playbook types. New JSON files in `fixtures/playbook/` can declare
rules and `routing_signals` for additional types; no Python routing changes are
needed. The result includes clauses, exact citations, findings,
and a score capped at 100 (high 25, medium 12, low 5 per unique finding).
An empty document or invalid override raises an error. The 15-rule playbook's
declarative match conditions are explained in [the architecture](docs/architecture.md).

See [AGENTS.md](AGENTS.md) for engineering conventions and
[the evidence log](docs/codex_evidence_log.md) for Codex lifecycle decisions.
