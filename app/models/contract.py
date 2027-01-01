"""Day 3 persistence subset of the planned contract audit data model."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.filenames import MAX_FILENAME_LENGTH


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint("overall_risk_score >= 0", name="ck_document_risk_score"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    filename: Mapped[str] = mapped_column(String(MAX_FILENAME_LENGTH))
    document_type: Mapped[str] = mapped_column(String(64))
    raw_text: Mapped[str] = mapped_column(Text)
    overall_risk_score: Mapped[int | None] = mapped_column(default=None)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )

    clauses: Mapped[list[Clause]] = relationship(
        back_populates="document", cascade="all, delete-orphan",
        order_by="Clause.clause_index",
    )
    findings: Mapped[list[AuditFinding]] = relationship(
        back_populates="document", cascade="all, delete-orphan",
        foreign_keys="AuditFinding.document_id",
    )


class Clause(Base):
    __tablename__ = "clauses"
    __table_args__ = (
        UniqueConstraint("document_id", "clause_index"),
        UniqueConstraint("document_id", "id"),
        CheckConstraint("clause_index >= 0", name="ck_clause_index"),
        CheckConstraint("start_offset >= 0", name="ck_clause_start"),
        CheckConstraint("end_offset > start_offset", name="ck_clause_end"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True,
    )
    clause_index: Mapped[int]
    heading: Mapped[str | None] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text)
    start_offset: Mapped[int]
    end_offset: Mapped[int]
    # PostgreSQL uses pgvector; SQLite stores lists only for offline ORM tests.
    # No embedding dimensions or indexes are chosen before an embedding model.
    embedding: Mapped[list[float] | None] = mapped_column(
        Vector().with_variant(JSON(), "sqlite"), nullable=True,
    )

    document: Mapped[Document] = relationship(back_populates="clauses")
    findings: Mapped[list[AuditFinding]] = relationship(
        back_populates="clause", cascade="all, delete-orphan",
        foreign_keys="AuditFinding.clause_id",
    )


class PlaybookRule(Base):
    __tablename__ = "playbook_rules"
    __table_args__ = (
        CheckConstraint(
            "severity IN ('high', 'medium', 'low')", name="ck_rule_severity",
        ),
    )

    rule_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    document_type: Mapped[str] = mapped_column(String(64), index=True)
    category: Mapped[str] = mapped_column(String(100))
    title: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(String(10))
    keywords: Mapped[list[str]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
    )
    check_guidance: Mapped[str] = mapped_column(Text)
    negotiation_tip: Mapped[str] = mapped_column(Text)

    findings: Mapped[list[AuditFinding]] = relationship(back_populates="rule")


class AuditFinding(Base):
    __tablename__ = "audit_findings"
    __table_args__ = (
        ForeignKeyConstraint(
            ["document_id", "clause_id"],
            ["clauses.document_id", "clauses.id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint("document_id", "clause_id", "rule_id"),
        CheckConstraint(
            "severity IN ('high', 'medium', 'low')", name="ck_finding_severity",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True,
    )
    clause_id: Mapped[UUID] = mapped_column(Uuid)
    rule_id: Mapped[str] = mapped_column(ForeignKey("playbook_rules.rule_id"))
    severity: Mapped[str] = mapped_column(String(10))
    rationale: Mapped[str] = mapped_column(Text)
    citation_text: Mapped[str] = mapped_column(Text)
    negotiation_tip: Mapped[str] = mapped_column(Text)

    document: Mapped[Document] = relationship(
        back_populates="findings", foreign_keys=[document_id],
    )
    clause: Mapped[Clause] = relationship(
        back_populates="findings", foreign_keys=[clause_id],
    )
    rule: Mapped[PlaybookRule] = relationship(back_populates="findings")
