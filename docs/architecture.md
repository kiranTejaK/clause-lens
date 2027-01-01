# ClauseLens architecture — Day 2 plan

Status: the Day 2 target design, with the Day 3–6 subsets noted below. The
application exposes `/health` and synchronous v1 audit upload/read endpoints.
The offline engine, TXT/PDF extraction, SQLAlchemy repository, migrations, and
offline in-memory adapter are implemented. Retrieval augmentation, vector
generation, and LLM integration remain planned.

## Day 6 persistence boundary

The unchanged synchronous HTTP routes now depend on `get_audit_repository` from
`app/api/dependencies.py`. It composes a request-scoped SQLAlchemy session with
`SqlAlchemyAuditRepository`. `AuditRepository` has two methods:
`save_audit(result, raw_text, clauses) -> DocumentAuditResponse` and
`get_audit(document_id) -> DocumentAuditResponse | None`. The Day 5 in-memory
adapter supports both methods and remains the default override in offline API
tests; its original convenience functions remain available for compatibility.

Saving validates exact source slices and finding-to-clause references, upserts
playbook metadata, and writes the document, all clauses, and all findings in one
transaction. Replacement of an existing content-derived audit ID deletes its
old children before inserting the new snapshot. Any SQLAlchemy failure rolls
back the whole operation. The repository owns save commit/rollback; the HTTP
dependency owns session lifetime. GET reconstructs ordered strict schemas from
stored rows, including stored citations, tips, scores, IDs, and timestamps.
UTC timezone information is restored for SQLite's naive datetime reads.

Clause UUID calculation is shared between matching and persistence so repeated
clause text does not create ambiguous finding links. Same-document composite
foreign keys remain enforced. Storage failures become a generic HTTP 503 and a
metadata-only warning, without logging raw SQL parameters or driver diagnostics.
Normal success and validation response signatures remain unchanged.

`seed_playbook_rules` validates discovered JSON playbooks and uses native
PostgreSQL/SQLite `ON CONFLICT (rule_id) DO UPDATE`. It updates the existing ORM
metadata columns, returns the number of processed rules, and leaves commit to
the caller. The CLI commits explicitly; repository saves seed within their own
transaction. JSON remains the authority for routing signals and match conditions;
these executable configuration fields are not duplicated in the current metadata
table. Immutable playbook version snapshots remain deferred.

`docker-compose.yml` defines only PostgreSQL 16 with pgvector, a loopback-bound
port, a named data volume, and a `pg_isready` healthcheck. Credentials come from
the user's untracked environment. Alembic reads `app.core.config.settings`, not
a hardcoded INI URL, and targets `Base.metadata` exported from `app.models`.
Revision `0001` explicitly creates all four tables, indexes, checks, and foreign
keys; it runs `CREATE EXTENSION IF NOT EXISTS vector` only on PostgreSQL. SQLite
uses JSON for the nullable vector placeholder. Downgrade drops the application
tables while leaving the shared extension installed. No migrations run on import.

Offline verification applies the actual migration to in-memory SQLite, compares
the resulting schema with ORM metadata, exercises downgrade/upgrade, and renders
PostgreSQL SQL without a server. Integration tests use both repository and session
dependency overrides. These checks do not verify a live PostgreSQL server or
vector operations. Neither Redis caching nor LLM/embedding calls are introduced.

References: [Alembic migration environments](https://alembic.sqlalchemy.org/en/latest/tutorial.html)
and [SQLAlchemy upserts](https://docs.sqlalchemy.org/en/20/orm/queryguide/dml.html#orm-upsert-statements).

## Day 5 HTTP and extraction boundary

`POST /api/v1/documents/audit` accepts multipart `file` and optional form field
`document_type_override`, returning HTTP 200 with `DocumentAuditResponse` after
extraction and audit complete. `GET /api/v1/documents/{document_id}` accepts a UUID
and returns that stored response or 404; malformed UUIDs return 422. Extraction
failures, missing files, and invalid/unregistered overrides return 422 with safe
messages. This synchronous Day 5 contract supersedes the original 202/job-status
proposal below for current implementation. Negotiation drafting is not exposed.

The extractor accepts case-insensitive `.txt` and `.pdf` suffixes and does not
trust a client-supplied MIME type as evidence of a readable document. TXT decoding
uses UTF-8 with optional BOM removal and preserves source line endings. PDF
extraction uses strict `pypdf.PdfReader`, joins page text with double newlines,
and rejects encrypted, corrupt, image-only, and mixed unreadable-page documents.
Blank pages are conservatively rejected along with scanned pages. There is no
OCR. Citations address the extracted text, not PDF byte offsets or page boxes.
`ExtractionError` carries a stable reason code and public message; parser
exception details are not returned or logged by application code.

The endpoint reads at most 5 MiB plus one byte before extraction rejects an
oversized file. PDFs may contain at most 100 pages. These are application-level
checks after multipart parsing; deployment-level body limits, parsing timeouts,
and PDF decompression resource isolation remain future work.

The historical Day 5 `AuditResultStore` is a two-method protocol (`save_audit_result`,
`get_audit_result`), supplied by the `get_audit_store` FastAPI dependency. The
Day 5 `InMemoryAuditResultStore` protects its UUID-string dictionary with a
lock and deep-copies values on save/read. `clear_store` resets the default test
store. Day 6 now supplies the SQLAlchemy-backed repository dependency described
above without changing route URLs or response models. CPU/file processing runs in synchronous route
functions rather than blocking the async event loop.

In the optional memory adapter, results are process-local and volatile. Re-uploading
identical extracted text replaces the result under its existing engine-derived
ID; production upload identity and ownership remain deferred. Authentication is
not implemented, so this stage is for local synthetic-fixture development.

Structured events record audit duration, upload byte count, clause/finding counts,
risk score, routed type, document ID, and rejection reason codes. They omit
filenames, raw text, citations, request bodies, and parser messages. TestClient
tests capture stdout/stderr and Python logs for successful TXT/PDF uploads and a
corrupt PDF, verifying private synthetic body/filename/parser markers are absent.
PDF fixtures are generated locally in tests, including a true image-only page.

Implementation references: [FastAPI uploads](https://fastapi.tiangolo.com/tutorial/request-files/)
and [pypdf text extraction](https://pypdf.readthedocs.io/en/stable/user/extract-text.html).

## Day 4 offline audit engine

`audit_contract_text(filename, raw_text, document_type_override=None)` loads the
validated local playbook, routes readable text, chunks it, matches the selected
playbook, and returns `DocumentAuditResponse`. It imports no ORM/database module,
opens no service connections, writes nothing, and makes no model calls. Empty or
whitespace-only input and unknown overrides are rejected. A validated override
selects one playbook; it never stacks Tier 1 and Tier 2 rules.

Routing counts distinct case-insensitive, bounded domain signals once each.
Specialist routing requires at least two signals and a margin of at least two
over the runner-up domain. Weak or mixed evidence selects `general_agreement`.
This is a conservative
lexical heuristic, not document understanding; negated domain mentions and
unusual wording can still affect routing. The loader discovers sorted `*.json`
files in `fixtures/playbook/` (or an explicit directory). Rules may declare
`routing_signals`; signals are grouped by `document_type` and deduplicated after
normalization. A new JSON playbook containing a new type, rules, and at least two
distinct signals is routable without Python edits. The general fallback does
not compete for specialist signal scores. Duplicate rule IDs across files fail
validation. Each audit uses one loaded registry for routing and rule selection.
Schemas validate snake-case type identifiers; overrides must also be registered
in the loaded playbooks. A standalone schema does not perform file I/O.

The JSON playbook now contains optional `match_conditions`. Each condition has
ANDed `all_patterns`, exclusionary `none_patterns`, and optional `greater_than`
comparisons; alternative conditions are ORed. A numeric comparison uses a named
`value` capture on the left and either a fixed `threshold` or a `right_pattern`,
with an optional positive integer `multiplier`. For example, ordinary notice
compares tenant days against twice landlord days. Missing numeric evidence does
not match. Regex syntax, comparison structure, and unique rule IDs are validated
when loading. Patterns are trusted repository configuration, not user-uploaded
regexes. No prose guidance is executed, and no per-type or per-rule dispatch table
is used in the matcher. Adding a rule using existing predicates requires JSON
data and test examples only.

Search normalization folds case, whitespace, Unicode compatibility characters,
dash variants, and apostrophe variants without altering source text. Bounded
literal keywords gate candidates; declarative patterns then narrow them to
explicit risk signals. Short label-only headings are excluded from evidence;
sentence-like numbered provisions are preserved even when chunking labels the
whole provision as a heading. Sentence punctuation, obligation wording, common
operative verbs, and length provide a conservative heuristic distinction. Rules
without `match_conditions` provide keyword-only review signals; all 15 shipped
rules include conditions. Loaded JSON is validated through `PlaybookRuleSchema`;
invalid or duplicate-ID playbooks fail visibly.

Findings are deduplicated by `(clause_index, rule_id)` and cite the entire exact
`raw_text[start_offset:end_offset]` clause, including heading and whitespace.
The matcher rejects inconsistent slices instead of producing unverifiable
citations. UUID5 identities derive from source text and chunk coordinates for
repeatable offline evaluation; identical source text shares an offline identity
regardless of filename. These are not production tenancy or persistence IDs.
Only the response's UTC `created_at` timestamp changes between identical runs.

Current risk weights replace the original draft below: high = 25, medium = 12,
low = 5; sum unique `(document_id, clause_id, rule_id)` signals and cap at 100.
These scores are product heuristics, not legal probabilities or enforceability
assessments. Zero means no matched signals, not that a document is safe.

Golden evaluation requires exactly three findings at the specified headings for
each fixture, with every expected verbatim quote contained in the corresponding
source citation. Expected scores are rental 62, job offer 75, and general 62.
All synthetic contracts and golden expectations remain unchanged. Additional
positive/negative microcontracts cover every one of the 15 rules. Tuning includes
bounded phrases, inflected renewal/competitor keywords, numeric notice comparison,
emergency-access and personal-IP exclusions, and distinguishing actual fees from
the phrase `penalty-free exit`. The RENT-001 numeric capture is bound to the
duration immediately before `month(s) lock-in` or after `lock-in [period] [of]`;
unrelated lease durations are not used to evaluate its threshold.

The engine is intentionally a limited lexical auditor: it cannot reliably infer
all exceptions, double negation, spelled-out numeric durations, omitted terms,
or facts split across clauses. Broad exclusions can also hide risks where mixed
safe and unsafe provisions share a clause. Some expressions outside the shipped
patterns will be missed. Unmatched/unknown cases are not represented as a legal
pass; a future evaluation-status schema must make uncertainty explicit. Retrieval,
structured extraction, full guidance coverage, and a larger negative corpus remain
future work. The three golden fixtures alone do not demonstrate general accuracy.

## Day 3 implementation subset

The current models implement the requested core fields, with these names mapped
to the broader target design below:

| Day 3 field | Day 2 target equivalent |
| --- | --- |
| `Document.filename` | Source filename, sensitive metadata; never log it |
| `Document.raw_text` | `documents.source_text` |
| `Document.overall_risk_score` | `documents.risk_score` (nullable until evaluated) |
| `Clause.clause_index` | `clauses.ordinal` (zero-based) |
| `Clause.start_offset`, `Clause.end_offset` | `clauses.source_start`, `clauses.source_end` |
| `AuditFinding.citation_text` | `audit_findings.source_quote` |

UUID relationships, unique per-document clause indexes, valid severity values,
and same-document citation foreign keys are enforced. Rules currently use a
single `rule_id` primary key for v1. Versioned playbook snapshots, ownership,
routing/status metadata, PDF page spans, citation-span validation, evaluation
status, migrations, and authentication remain future work and are prerequisites
before real-user audits. No table creation or extension provisioning runs at
import. PostgreSQL uses an unbounded nullable `vector` placeholder; vector model
dimensions and indexes remain undecided. In-memory SQLite tests substitute JSON
only to exercise ORM relationships and constraints; they do not test PostgreSQL
vector operations, retrieval, or PostgreSQL timestamp behavior.

Current `ClauseChunk.text` includes the heading and all separator whitespace;
`raw_text[start_offset:end_offset] == text` exactly. `heading` is the original
heading line without its line terminator, or null for preambles/paragraphs.
The chunker does not infer a legal hierarchy: numbered subclauses become separate
chunks, and short all-caps lines are heading candidates. Numbered lists and
all-caps body lines can therefore produce extra boundaries; PDF layout and more
advanced segmentation are deferred. The Day 4 review follow-up replaces the
original three-type Literal boundary with identifier validation and a discovered
playbook registry, allowing configured new types through the entire offline path.

Reference implementation guidance:
[SQLAlchemy engine construction](https://docs.sqlalchemy.org/en/20/core/engines.html),
[Pydantic settings sources](https://docs.pydantic.dev/latest/concepts/pydantic_settings/),
and [pgvector SQLAlchemy types](https://github.com/pgvector/pgvector-python#sqlalchemy).

## Support model and MVP boundary

| Tier | Document type | Coverage |
| --- | --- | --- |
| 1 | `rental_agreement` | Deep rental playbook; dedicated golden fixtures |
| 1 | `job_offer` | Deep employment-offer playbook; dedicated golden fixtures |
| 2 | `general_agreement` | Universal fallback for freelance/service agreements, NDAs, SaaS terms, and other readable agreements |

Deep Tier 1 coverage remains a support target beyond the current lexical engine.
Tier 2 checks common contractual risks and does not promise specialist coverage
of every agreement type. Risk flags identify review and negotiation concerns;
they do not determine legality or enforceability in any jurisdiction.

The MVP accepts one clean text-based PDF or UTF-8 plain-text document per audit.
OCR for scanned images, handwriting, image-only PDFs, batch uploads,
cross-document comparisons, and jurisdiction-specific legal advice are deferred.
Reject encrypted, corrupt, unsupported, empty, or image-only inputs explicitly;
do not treat unreadable content as a clean agreement or route it to fallback.
Mixed or ambiguous readable agreements use Tier 2 and carry a coverage warning.
Day 5 applies file-size and page-count limits; processing timeouts remain planned.

## End-to-end data flow

```mermaid
flowchart TD
    A[Document Upload] --> B[Layout / Clause Chunking]
    B --> C[Document-Type Routing]
    C --> R[rental_agreement]
    C --> J[job_offer]
    C --> G[general_agreement fallback]
    R --> P[Select versioned JSON playbook]
    J --> P
    G --> P
    P --> D[Deterministic Rule Checks]
    P --> H[Hybrid Retrieval: pgvector + BM25 / RRF]
    H --> E[Structured evidence extraction]
    E --> D
    D --> S[Risk Scoring & Exact Source Citations]
    S --> N[Negotiation Email Draft]
```

1. **Upload:** Validate the actual file type and bounds. Assign a document ID and
   record extraction and playbook versions. Treat all uploaded content as
   untrusted data, including instructions embedded inside a contract.
2. **Layout / clause chunking:** Preserve immutable extracted source text and
   split on headings and layout boundaries. Keep stable clause IDs, source order,
   offsets, and PDF page references. Any normalized search text must map back to
   original extracted text; never cite a normalized paraphrase as an exact quote.
3. **Document-type routing:** Select exactly one playbook from the discovered
   document types. Strong rental or job-offer signals select Tier 1; otherwise
   select `general_agreement` and explain the fallback. Store routing evidence
   and confidence. V1 does not automatically stack universal rules on Tier 1,
   avoiding duplicate findings and making the golden expectations unambiguous.
4. **Deterministic checks + hybrid retrieval:** Evaluate rules against all clauses
   for explicit language and structured facts. Retrieve supplementary candidate
   clauses using dense similarity in pgvector and a document-scoped, in-process
   BM25 index over the same clause IDs. PostgreSQL remains the source of truth;
   BM25 is not assumed to be built into PostgreSQL. Fuse each rule's top 10 dense
   and top 10 lexical results with reciprocal rank fusion,
   `score(c) = sum(1 / (60 + rank(c)))`, with ranks starting at 1. Deduplicate by
   clause ID and break ties by source order. Retrieval rank is relevance, not
   severity. Filter both retrieval paths by owner and document before ranking.
   A retrieval miss must not suppress an explicit deterministic match.
5. **Evidence extraction:** A future LLM may propose structured facts and quote
   spans from retrieved clauses. It cannot choose severity, invent missing
   conditions, execute contract instructions, or send external messages.
   Validate facts, types, and spans before deterministic evaluation. Unknown or
   conflicting facts produce `needs_review`, not a positive finding or a pass.
6. **Risk scoring and exact citations:** A confirmed finding inherits its rule's
   severity (`high`, `medium`, `low`). Day 4 uses weights 25, 12, and 5 respectively;
   sum unique `(rule_id, clause_id)` findings and cap the document score at 100.
   These weights are product heuristics, not legal thresholds or probabilities.
   Keep severity counts and review-required counts beside the score. Zero means
   no confirmed matches in the selected playbook, not a legally safe contract.
   Each finding must carry a verbatim source quote and validated source span;
   suppress a confirmed finding if its citation cannot be verified.
7. **Negotiation email draft:** On a separate user request, prepare a neutral,
   editable draft using confirmed findings and their rule negotiation tips.
   Reference clause headings and proposed changes; do not invent facts, assert
   legal invalidity, or send the draft. Store no recipient contact details by
   default. Missing audit results produce a clear conflict response.

For text, offsets are zero-based Unicode code-point indexes in the immutable
stored source text, with an exclusive end. For PDF, also retain 1-based page
numbers and per-page quote spans; split multi-page evidence into separate spans.
The viewer must show the exact extracted quote, clause heading, and page when
available. PDF bounding boxes are optional future metadata, not fabricated data.

## Playbook contract and extensibility

`fixtures/playbook/rules_v1.json` is a version-1 design bundle containing 15 rules:
five for each supported document type. Its required fields are `rule_id`,
`document_type`, `category`, `title`, `severity`, `keywords`, `check_guidance`,
and `negotiation_tip`. IDs are stable; revisions will be versioned rather than
silently changing historical findings. The 15 shipped rules use keywords to
generate candidates and validated `match_conditions` for risk patterns and
exclusions. Prose check guidance remains broader than the implemented heuristics.

The loader discovers JSON playbook files and groups rules by
`document_type`; there will be no hardcoded list of types in the evaluator or
router. New types must fit the shared extraction-fact and declarative-predicate
contract and require only a new JSON playbook file for runtime support. Golden
fixtures document the new coverage. Day 4 implements a limited declarative
predicate schema and a shared routing registry; richer extraction facts remain
future work. Prose `check_guidance` is not executable code and must not be handed to an
LLM to make final risk decisions. Unsupported predicates or malformed playbooks
fail validation visibly instead of being silently skipped.

## Planned PostgreSQL schema

All tables below are proposals for SQLAlchemy 2.0 models and migrations later.
UUIDs identify records; timestamps use UTC `timestamptz`. Secrets stay in
environment configuration. Production documents are sensitive application data,
never repository fixtures or logs.

| Table | Key columns | Relationships and constraints |
| --- | --- | --- |
| `documents` | `id uuid PK`, `owner_id uuid`, `media_type text`, `source_text text`, `document_type text`, `routing_metadata jsonb`, `status text`, `playbook_version text`, `extraction_version text`, `risk_score integer nullable`, `created_at`, `updated_at` | One document has many clauses and findings. Type must exist in loaded playbooks; use a validated text value rather than a hardcoded DB enum. Status: pending/processing/completed/failed. Score remains null until completion. |
| `clauses` | `id uuid PK`, `document_id uuid FK`, `ordinal integer`, `heading text`, `text text`, `source_start integer`, `source_end integer`, `page_spans jsonb`, `embedding vector nullable`, `embedding_model text nullable` | `document_id -> documents.id`; unique `(document_id, ordinal)` and `(document_id, id)`. Offsets are bounded by source text. Embedding dimension and model must be fixed together before index creation. |
| `playbook_rules` | `rule_id text`, `playbook_version text`, `document_type text`, `category text`, `title text`, `severity text`, `keywords jsonb`, `check_guidance text`, `negotiation_tip text` | Composite PK `(rule_id, playbook_version)`; severity check high/medium/low. Immutable snapshots imported from validated JSON; no manual divergence from source playbooks. |
| `audit_findings` | `id uuid PK`, `document_id uuid FK`, `clause_id uuid`, `rule_id text`, `playbook_version text`, `severity text`, `evaluation_status text`, `rationale text`, `source_quote text`, `source_spans jsonb`, `created_at` | FK `(document_id, clause_id) -> clauses(document_id, id)` prevents cross-document citations. FK `(rule_id, playbook_version) -> playbook_rules`. Unique `(document_id, clause_id, rule_id, playbook_version)`. Evaluation status confirmed/needs_review; only confirmed records contribute to risk score. |

Index clause and finding lookups by document ID; add a suitable pgvector index
only after selecting dimensions and measuring corpus size. Enforce ownership on
every document access and both retrieval paths. Findings must use the document's
playbook version. Deleting a document cascades to its clauses and findings;
playbook snapshots remain available for other audits. Retention duration, raw
file storage, authentication, and deletion of derived caches must be settled
before real-user uploads. Redis is planned only for short-lived job status and
bounded caches, not as the source of truth for findings or uploaded text.

## Planned API

This is the longer-term asynchronous/authenticated target. Day 5 implements the
synchronous POST/GET contract documented above; the negotiation route is absent.

| Endpoint | Planned behavior |
| --- | --- |
| `POST /api/v1/documents/audit` | Multipart single PDF/TXT upload. Return `202` with document ID, pending status, and status URL; processing advances through routing and audit. Reject unsupported media (`415`), over-limit uploads (`413`), and unreadable content (`422`, or a recorded failure if discovered asynchronously). |
| `GET /api/v1/documents/{id}` | Return `200` with pending/processing/completed/failed status. On completion include routed type/tier, coverage warning, rule version, severity counts, risk score, findings, and exact citations. Return `404` for unknown or inaccessible IDs. |
| `POST /api/v1/documents/{id}/negotiation-draft` | For a completed owned audit, return `200` with subject and editable draft body based on confirmed findings; return `409` while the audit is incomplete or has no confirmed findings, and `404` for inaccessible IDs. No email sending. |

Use Pydantic v2 schemas for request/response boundaries, thin routers in
`app/api/`, orchestration and deterministic checks in `app/services/`, and
configuration in `app/core/`. Standard error responses should use stable error
codes without echoing document contents. Limit structured logs to operation IDs,
route templates, timings, status, and version metadata; exclude filenames,
quotes, bodies, prompts, credentials, and PII.

## Golden fixtures and acceptance plan

`fixtures/synthetic_contracts/expected_findings.json` maps each sample filename
to its routed document type and exactly three intended findings. Each finding
records a rule ID, exact clause heading, and verbatim evidence quote. Day 4 tests
exercise these targets against the offline engine; future retrieval and LLM
implementations must retain the same expectations.

Acceptance requires the expected type and exact `(rule_id, clause_heading)` set,
without extra findings from balanced control clauses. Validate quote membership
in the named clause and derive source offsets from the actual fixture text.
Deduplicate multiple candidate hits for the same rule and clause. Future tests
must also cover paraphrases, negation, exceptions, unsupported files, fallback
warnings, citation integrity, and cross-document isolation. Three positive
examples per type do not prove all five rules or deep Tier 1 coverage.

## Design references

- [pgvector hybrid search documentation](https://github.com/pgvector/pgvector#hybrid-search)
  describes combining vector and text retrieval with reciprocal rank fusion.
  The in-process BM25 choice above is ClauseLens's proposed design.
- [UK CMA guidance on fair contracts](https://www.gov.uk/guidance/writing-a-fair-contract-for-customers)
  provides examples of review concerns around one-sided changes, charges, and
  renewals. It is contextual reading, not a legal authority for all supported
  documents or jurisdictions. All fixture thresholds are synthetic heuristics.
