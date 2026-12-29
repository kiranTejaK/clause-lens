# Codex evidence log

Record model and reasoning effort decisions for each lifecycle stage. Replace
pending links after the corresponding commit or pull request exists.

| Date | Stage | Task | Codex Capability | Model & Reasoning Effort | Rationale | Commit/PR Link |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-12-26 | Day 1 — Understand & Plan | Create initial scaffold, repository conventions, health endpoint, and validation tooling | Repository scaffolding, documentation, code generation, terminal validation | GPT-6; reasoning effort not exposed by runtime | Use the current session model for a small, bounded scaffold; keep business logic for later stages | Pending first commit/PR |
| 2026-12-27 | Day 2 — Understand & Plan | Define two-tier support, architecture, 15-rule v1 playbook, and three synthetic golden contracts with exact expected findings | Architecture planning, structured fixture authoring, source-grounded design review, terminal validation | Actual session: GPT-6; reasoning effort not exposed. Requested alternatives: GPT-6.1 Sol (medium) or GPT-6.3 Astra (medium), neither verified as active | Keep routing and playbooks data-driven, separate deterministic decisions from extraction, and define traceable golden expectations before implementation; record available runtime metadata rather than claim an unverified model selection | Pending commit/PR |
| 2026-12-28 | Day 3 — Build | Implement environment config, lazy-connect database foundations, four ORM models, strict Pydantic schemas, exact-offset clause chunking, and offline unit tests | Code generation, architecture reconciliation, dependency management, edge-case testing, terminal validation | GPT-6; reasoning effort not exposed by runtime | Keep source citations deterministic and data validation strict; test persistence constraints in memory and block connections during fresh-import verification without requiring live PostgreSQL or Redis | Pending commit/PR |
| 2026-12-29 | Day 4 — Build & Test | Implement validated playbook loading, two-tier routing, data-driven pattern/keyword matching with exact citations, capped scoring, and golden evaluation | Deterministic service implementation, declarative rule design, regression testing, terminal validation | GPT-6; reasoning effort not exposed by runtime | Keep matching offline and independent of persistence/LLMs; use JSON predicates instead of per-type evaluator branches; test exact positive and negative expectations without modifying synthetic contracts or golden labels | Pending commit/PR |
| 2026-12-29 | Day 4 — Review follow-up | Address all three @codex review findings: preserve substantive numbered provisions, scope lock-in duration captures, and discover routing types/signals from JSON playbooks | Review-driven fixes, regression testing, configuration/schema integration, terminal validation | GPT-6; reasoning effort not exposed by runtime | Keep exact citations while distinguishing labels from provisions; compare only the lock-in duration; remove fixed-type schema and router barriers so a new JSON file works end to end. Continue on feat/models-and-chunker as directed | Pending commit/PR |

Day 1 validation: `uv run ruff check .` passed; `uv run pytest` passed (1 test)
on Python 3.14.2. The test run emitted one upstream Starlette deprecation warning
about using httpx with TestClient. Dependencies are recorded in `uv.lock`.

Day 2 validation: both JSON files passed `uv run python -m json.tool`;
`uv run ruff check .` passed; `uv run pytest` passed (1 test) on Python 3.14.2
with the same upstream Starlette warning noted above. A one-off fixture integrity
check verified 15 unique rules, five per type, required fields and severities,
and all nine expected findings' rule references, headings, and verbatim quotes.
No auditor behavior is tested yet. All contract fixtures were authored from
scratch using fictional role labels and contain no real PII or secrets.

Day 3 validation: `uv sync` completed; `uv run ruff check .` passed;
`uv run pytest` with `UV_OFFLINE=1` passed all 54 tests on Python 3.14.2.
Coverage includes all three contracts' exact source spans and golden clause
quotes, heading patterns and paragraph fallback, Unicode and CRLF/CR offsets,
all 15 playbook rules, strict schema rejection cases, environment precedence,
SQLite ORM constraints and cleanup, PostgreSQL DDL compilation, and a fresh
database import/session check with pool and socket connection attempts blocked.
No live PostgreSQL or Redis was required. The existing upstream Starlette
TestClient deprecation warning remains. PostgreSQL vector operations and actual
database connectivity are intentionally outside these offline checks.

Day 4 validation: `uv run ruff check .` passed; `uv run pytest` with
`UV_OFFLINE=1` passed all 114 tests on Python 3.14.2. The existing upstream
Starlette TestClient warning remains. All three golden contracts route correctly
and produce exactly their three expected rule/heading pairs, with exact source
citations. Scores: rental 62, job offer 75, general 62. All nine expected evidence
quotes are preserved. Synthetic contracts and golden expected findings were not
changed. Independent positive/negative examples exercise all 15 rules, alongside
boundary, override, deduplication, malformed-playbook, and score-cap tests.

Tuning: added inflected renewal/competitor keyword forms, bounded phrase matching,
notice-duration comparisons, and explicit safety/negation exclusions. An initial
general-contract false positive matched `penalty-free exit` as a fee penalty;
the JSON conditions now require actual charges/penalties or fee escalation,
and a regression control covers that phrase. No extra findings remain on the
three golden fixtures. General accuracy beyond these examples is not established;
cross-clause facts, complex exceptions, and omitted terms remain limitations.

Day 4 review follow-up validation: `uv run ruff check .` passed and
`uv run pytest` with `UV_OFFLINE=1` passed all 138 tests on Python 3.14.2.
Regression tests preserve single-line numbered rent provisions and exact
citations while still omitting label-only headings. Duration tests include a
24-month lease with a 6-month lock-in plus a remaining-rent obligation, so the
unrelated lease term cannot falsely satisfy RENT-001; prefix and suffix lock-in
durations and the 12-month threshold boundary are covered. Router tests create
and remove an additional JSON playbook with a new document type, verify routing
and full audit responses, and cover changed signals, normalized duplicates,
multi-type ties, empty configuration, and cross-file duplicate IDs. All golden
fixture expectations remain unchanged. The existing upstream Starlette warning
remains. Changes are on feat/models-and-chunker per the user's branch correction;
no commit or push was performed by this review-fix task.
