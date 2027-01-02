"""Audit persistence adapters. Repository saves own commit/rollback boundaries."""

import math
from datetime import UTC
from typing import Protocol
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.core.filenames import normalize_filename
from app.models import AuditFinding, Clause, Document
from app.schemas.contract import AuditFindingSchema, ClauseChunk, DocumentAuditResponse
from app.services.identity import clause_id_for
from app.services.retrieval import ScoredClause, cosine_search
from app.services.seed import seed_playbook_rules


class AuditRepository(Protocol):
    def save_audit(
        self,
        result: DocumentAuditResponse,
        raw_text: str,
        clauses: list[ClauseChunk],
    ) -> DocumentAuditResponse: ...

    def get_audit(self, document_id: str) -> DocumentAuditResponse | None: ...


class AuditRepositoryError(RuntimeError):
    """Safe persistence failure without SQL parameters or driver diagnostics."""


class SqlAlchemyAuditRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def search_clause_embeddings(
        self, document_id: UUID, query_vector: list[float], top_k: int = 5,
    ) -> list[ScoredClause]:
        """Search stored, compatible embeddings within a single document."""
        norm = math.hypot(*query_vector)
        if not norm or top_k <= 0:
            return []
        if not math.isfinite(norm):
            raise ValueError("Expected a finite query vector.")
        filters = (Clause.document_id == document_id, Clause.embedding.is_not(None))
        try:
            if self.db.get_bind().dialect.name == "postgresql":
                distance = Clause.embedding.cosine_distance(query_vector)
                stmt = (
                    select(Clause, distance).where(
                        *filters,
                        func.vector_dims(Clause.embedding) == len(query_vector),
                        func.vector_norm(Clause.embedding) > 0,
                    )
                    .order_by(distance, Clause.clause_index).limit(top_k)
                )
                return [
                    ScoredClause(ClauseChunk.model_validate(row), 1.0 - dist)
                    for row, dist in self.db.execute(stmt)
                ]
            vectors = [
                (ClauseChunk.model_validate(row), row.embedding)
                for row in self.db.scalars(select(Clause).where(*filters))
                if row.embedding is not None and len(row.embedding) == len(query_vector)
            ]
            return cosine_search(query_vector, vectors, top_k)
        except SQLAlchemyError:
            self.db.rollback()
            raise AuditRepositoryError("Clause retrieval failed.") from None

    def save_audit(
        self,
        result: DocumentAuditResponse,
        raw_text: str,
        clauses: list[ClauseChunk],
    ) -> DocumentAuditResponse:
        # Validate before seeding/deleting/writing; this is a client-data failure,
        # not a SQL/storage outage. SQLite itself does not enforce VARCHAR sizes.
        filename = normalize_filename(result.filename)
        if clauses != result.clauses:
            raise ValueError("persisted clauses must match the audit response")
        chunks = {clause_id_for(result.id, clause): clause for clause in clauses}
        if len(chunks) != len(clauses):
            raise ValueError("duplicate clause identities")
        for clause in clauses:
            if raw_text[clause.start_offset : clause.end_offset] != clause.text:
                raise ValueError("persisted clauses must reference exact source text")
        for finding in result.findings:
            chunk = chunks.get(finding.clause_id)
            if (
                finding.document_id != result.id
                or chunk is None
                or finding.citation_text != chunk.text
            ):
                raise ValueError("persisted findings must cite their own exact clause")

        try:
            seed_playbook_rules(self.db)
            previous = self.db.get(Document, result.id)
            if previous is not None:
                self.db.delete(previous)
                self.db.flush()
            document = Document(
                id=result.id,
                filename=filename,
                document_type=result.document_type,
                raw_text=raw_text,
                overall_risk_score=result.overall_risk_score,
                created_at=result.created_at,
            )
            document.clauses = [
                Clause(id=clause_id, document_id=result.id, **chunk.model_dump())
                for clause_id, chunk in chunks.items()
            ]
            document.findings = [
                AuditFinding(**finding.model_dump()) for finding in result.findings
            ]
            self.db.add(document)
            self.db.commit()
        except SQLAlchemyError:
            self.db.rollback()
            raise AuditRepositoryError("Audit persistence failed.") from None
        return result.model_copy(update={"filename": filename}, deep=True)

    def get_audit(self, document_id: str) -> DocumentAuditResponse | None:
        try:
            identity = UUID(document_id)
        except ValueError:
            return None
        try:
            document = self.db.scalar(
                select(Document)
                .where(Document.id == identity)
                .options(
                    selectinload(Document.clauses),
                    selectinload(Document.findings),
                )
                .execution_options(populate_existing=True)
            )
            if document is None:
                return None
            # SQLite drops timezone information; application timestamps are UTC.
            created_at = document.created_at
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=UTC)
            indexes = {clause.id: clause.clause_index for clause in document.clauses}
            findings = sorted(
                document.findings,
                key=lambda row: (indexes[row.clause_id], row.rule_id),
            )
            return DocumentAuditResponse(
                id=document.id,
                filename=document.filename,
                document_type=document.document_type,
                overall_risk_score=document.overall_risk_score,
                created_at=created_at,
                clauses=[ClauseChunk.model_validate(row) for row in document.clauses],
                findings=[AuditFindingSchema.model_validate(row) for row in findings],
            )
        except SQLAlchemyError:
            self.db.rollback()
            raise AuditRepositoryError("Audit retrieval failed.") from None
