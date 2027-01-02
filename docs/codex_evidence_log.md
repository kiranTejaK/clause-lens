# Codex evidence log

Record model and reasoning effort decisions for each lifecycle stage. Replace
pending links after the corresponding commit or pull request exists.

| Date | Stage | Task | Codex Capability | Model & Reasoning Effort | Rationale | Commit/PR Link |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-12-26 | Day 1 — Understand & Plan | Create initial scaffold, repository conventions, health endpoint, and validation tooling | Repository scaffolding, documentation, code generation, terminal validation | GPT-6; reasoning effort not exposed by runtime | Use the current session model for a small, bounded scaffold; keep business logic for later stages | Pending first commit/PR |
| 2026-12-27 | Day 2 — Understand & Plan | Define two-tier support, architecture, 15-rule v1 playbook, and three synthetic golden contracts with exact expected findings | Architecture planning, structured fixture authoring, source-grounded design review, terminal validation | Actual session: GPT-6; reasoning effort not exposed. Requested alternatives: GPT-6.1 Sol (medium) or GPT-6.3 Astra (medium), neither verified as active | Keep routing and playbooks data-driven, separate deterministic decisions from extraction, and define traceable golden expectations before implementation; record available runtime metadata rather than claim an unverified model selection | Pending commit/PR |
| 2026-12-28 | Day 3 — Build | Implement environment config, lazy-connect database foundations, four ORM models, strict Pydantic schemas, exact-offset clause chunking, and offline unit tests | Code generation, architecture reconciliation, dependency management, edge-case testing, terminal validation | GPT-6; reasoning effort not exposed by runtime | Keep source citations deterministic and data validation strict; test persistence constraints in memory and block connections during fresh-import verification without requiring live PostgreSQL or Redis | Pending commit/PR |
| 2026-12-29 | Day 4 — Build & Test | Implement validated playbook loading, two-tier routing, data-driven pattern/keyword matching with exact citations, capped scoring, and golden evaluation | Deterministic service implementation, declarative rule design, regression testing, terminal validation | GPT-6; reasoning effort not exposed by runtime | Keep matching offline and independent of persistence/LLMs; use JSON predicates instead of per-type evaluator branches; test exact positive and negative expectations without modifying synthetic contracts or golden labels | Pending commit/PR |
| 2026-12-29 | Day 4 — Review follow-up | Address @codex review findings: preserve substantive numbered provisions, scope lock-in duration captures, discover routing types/signals from JSON playbooks; second P2 fix binds RENT-002 and JOB-005 notice durations to the giver rather than the recipient | Review-driven fixes, regression testing, configuration/schema integration, terminal validation | GPT-6; reasoning effort not exposed by runtime | Keep exact citations and party attribution correct; remove fixed-type schema/router barriers; replace loose party-to-number scans with explicit notice-giving actions or by-party wording. Continue on feat/models-and-chunker as directed | Pending commit/PR |
| 2026-12-30 | Day 5 — Build & Test | Expose synchronous v1 audit/read endpoints, add TXT/PDF extraction and typed errors, introduce an injectable in-memory store, and test upload/retrieval/log privacy | API implementation, dependency management, integration testing, synthetic PDF generation, terminal validation | GPT-6; reasoning effort not exposed by runtime | Keep endpoint schemas stable for a future PostgreSQL adapter; exercise readable and unreadable uploads without live services; restrict application logs to metrics and safe reason codes | Pending commit/PR |
| 2026-12-31 | Day 6 — Build & Test | Add pgvector/PostgreSQL Compose, initial Alembic migration, SQLAlchemy audit repository, idempotent rule seeding, and SQLite persistence/API tests | Repository implementation, schema migration authoring, transaction testing, dependency injection, terminal validation | GPT-6; reasoning effort not exposed by runtime | Keep HTTP contracts stable while adding atomic persistence; validate real migrations and round-trips offline, with native conflict-safe metadata upserts and no LLM/vector generation or Redis | Pending commit/PR |
| 2026-12-31 | Day 6 — Review follow-up | Address @codex review: normalize upload basenames and enforce the documents.filename VARCHAR(255) limit at extraction and repository boundaries | Review-driven validation fix, shared invariant design, API/repository regression testing, terminal validation | GPT-6; reasoning effort not exposed by runtime | Reject invalid client filenames as 422 before any write; share the column limit and normalization rules so PostgreSQL errors do not become misleading storage-outage responses | Pending commit/PR |
| 2027-01-02 | Day 7 — Build & Test | Rank clauses with BM25, cosine similarity and reciprocal rank fusion. Add document-scoped pgvector search and a SQLite fallback. | Provider interface design, implementation and offline fixture testing | GPT-6 (reasoning effort unavailable) | Reproduce rankings locally with 384-dimensional hashed features and allow future embedding providers to use the same search interface. | Pending commit/PR |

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

Second @codex review P2 follow-up: replaced the loose `party\b[^.;]{0,90}?`
numeric prefixes in RENT-002 and JOB-005 with subject/action patterns for
`must/shall/will/may/agrees to give/provide`, direct `gives/provides`, and explicit
`by the party` wording. Optional recipients follow the giving verb; their names
cannot start a match without their own giving action. Existing subject-led
`may end it on N days` and synthetic role-label suffixes remain supported.
Both the ratio comparison and the positive-notice comparison use the corrected
left patterns. Notice counts still use the named `value` capture and preserve
the strict greater-than-two-times threshold.

Added 16 regressions covering all four requested two-party provisions, reversed
asymmetry, the exact 2:1 boundary, alternative obligation verbs, and explicit
by-party wording. Before the fix, eight new positive cases failed; after the fix,
`uv run ruff check .` passed and `uv run pytest` with `UV_OFFLINE=1` passed all
154 tests on Python 3.14.2. Golden results remain unchanged, and the existing
Starlette TestClient deprecation warning remains. No service calls or matcher
code changes were needed.

Third @codex review fix pass: scoped the immediate/without-notice condition in
RENT-002 and JOB-005 to individual period/semicolon-delimited statements.
Restriction guards recognize `only/solely/exclusively` and causal wording such
as `for/upon/following/in the event of` followed by breach/default/non-payment
(rental), serious/gross misconduct or material breach (employment), or cause.
An explicit ordinary right (`for convenience`, `without cause`, `without
breach`, or `for any reason`) remains reportable; a separate cause-only statement
does not suppress an ordinary right elsewhere in the clause.

JOB-001's duration capture now begins at `non-compete`, a prohibited-work phrase,
or `restrict/restricts/restricted/restriction`, and requires `for N months` within
the same statement. The bounded intervening text cannot pass another month
count or prior-tenure wording. The numeric `value` capture and greater-than-12
threshold remain unchanged, as does the separate worldwide/any-role condition.

Added 35 regressions: the four requested examples plus cause variants, both
immediate/without-notice forms, restrictions before the actor, mixed cause and
ordinary rights, unrelated tenure counts, the 12-month boundary, and alternative
restriction wording. Before the fix, 26 cases failed. After the fix, all 189
tests pass offline on Python 3.14.2 and Ruff passes. Golden expectations remain
unchanged; the existing Starlette TestClient warning remains. Model: GPT-6;
reasoning effort not exposed by runtime. Rationale: correct lexical attribution
without adding contract-specific matcher code or external services. Commit/PR:
pending. Changes remain on feat/models-and-chunker.

Day 5 validation: `uv sync` installed pypdf and python-multipart and updated
`uv.lock`; `uv run ruff check .` passed; `uv run pytest` with `UV_OFFLINE=1`
passed all 218 tests on Python 3.14.2. The existing upstream Starlette TestClient
deprecation warning remains. All three golden uploads return HTTP 200 and their
exact expected findings, then GET returns the identical stored response.
Tests also cover a generated text PDF, a true image-only PDF, blank/mixed-page
and encrypted PDFs, corrupt bytes, invalid UTF-8, UTF-8 BOM/Unicode/CRLF text,
missing/unsupported/oversized uploads, page limits, overrides, unknown UUIDs,
defensive store copies, store clearing, and dependency replacement.

Log-capture tests for successful TXT and PDF uploads and corrupt-PDF rejection
verify that synthetic contract body markers, private filename markers, and PDF
parser payload markers are absent from stdout/stderr and Python logs. Structured
completion events contain metrics only; rejection events contain safe reason
codes. No live database, Redis, LLM, or external document source is used. The
existing feat/models-and-chunker branch was reused and fast-forwarded to merged
Day 4 main; this task did not create a new branch, commit, or push.

Day 6 validation: `uv sync` added Alembic/Mako/MarkupSafe; psycopg[binary] was
already present. `uv run ruff check .` passed and `uv run pytest` with
`UV_OFFLINE=1` passed all 234 tests on Python 3.14.2. The existing upstream
Starlette TestClient warning remains. Native seeding inserts/updates 15 rules
without duplicate IDs and leaves commit to the caller. All three golden audits
round-trip across separate SQLite sessions with identical strict response JSON,
including exact clauses/citations and UTC timestamps. Replacement, rollback on
failed replacement, bad source references, repository/session HTTP overrides,
and safe 503 logging behavior are covered.

Repository tests apply revision 0001 rather than create_all, compare the migrated
schema against Base.metadata, and run downgrade/upgrade. PostgreSQL SQL renders
offline with vector extension/VECTOR/JSONB; SQLite uses JSON for the placeholder.
Compose configuration validation passed using a temporary synthetic environment
password and `.env.example`, without displaying credentials. No PostgreSQL
container was started, so live PostgreSQL/vector behavior remains unverified.
No Redis, LLM, or embedding generation was added. feat/models-and-chunker was
reused and fast-forwarded to merged Day 5 main; no new branch, commit, or push
was created for this task.

Day 6 filename review fix: added shared NFC normalization, Unix/Windows path
segment removal, and whitespace trimming before the 255-character basename
check. Invalid names raise a safe FilenameValidationError; the extractor maps
it to typed ExtractionError and the API returns 422. The SQLAlchemy repository
validates before seeding/deleting/writing and stores/returns the normalized
basename without mutating the caller's response. Its validation errors remain
distinct from SQLAlchemy persistence failures; the HTTP layer maps defensive
filename failures to 422 while actual storage failures retain 503. The ORM column
uses the shared 255-character constant; its schema is unchanged, so no migration
is needed.

Added 16 regressions covering overlong upload/repository names, valid 255-character
ASCII and Unicode names, NFC normalization, long directory prefixes, Windows
paths, typed extraction errors, defensive repository-to-HTTP mapping, and
preservation of an existing audit after validation rejection. `uv run ruff check
.` passed; `uv run pytest` with `UV_OFFLINE=1` passed all 250 tests on Python
3.14.2. The existing Starlette warning remains. SQLite tests explicitly verify
the application guard because SQLite does not enforce VARCHAR lengths. No live
PostgreSQL was required. Work remains on the existing feat/models-and-chunker
branch per the user's correction; the empty local branch created before that
correction was removed. No commit or push was performed.
