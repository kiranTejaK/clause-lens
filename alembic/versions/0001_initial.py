"""Create the audit persistence tables and PostgreSQL vector extension."""

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_context().dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "documents",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("document_type", sa.String(64), nullable=False),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column("overall_risk_score", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("overall_risk_score >= 0", name="ck_document_risk_score"),
    )
    op.create_table(
        "clauses",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("clause_index", sa.Integer(), nullable=False),
        sa.Column("heading", sa.Text(), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("start_offset", sa.Integer(), nullable=False),
        sa.Column("end_offset", sa.Integer(), nullable=False),
        sa.Column(
            "embedding", Vector().with_variant(sa.JSON(), "sqlite"), nullable=True
        ),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("document_id", "clause_index"),
        sa.UniqueConstraint("document_id", "id"),
        sa.CheckConstraint("clause_index >= 0", name="ck_clause_index"),
        sa.CheckConstraint("start_offset >= 0", name="ck_clause_start"),
        sa.CheckConstraint("end_offset > start_offset", name="ck_clause_end"),
    )
    op.create_index("ix_clauses_document_id", "clauses", ["document_id"])
    op.create_table(
        "playbook_rules",
        sa.Column("rule_id", sa.String(64), primary_key=True),
        sa.Column("document_type", sa.String(64), nullable=False),
        sa.Column("category", sa.String(100), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("severity", sa.String(10), nullable=False),
        sa.Column(
            "keywords", sa.JSON().with_variant(JSONB(), "postgresql"), nullable=False
        ),
        sa.Column("check_guidance", sa.Text(), nullable=False),
        sa.Column("negotiation_tip", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "severity IN ('high', 'medium', 'low')", name="ck_rule_severity"
        ),
    )
    op.create_index(
        "ix_playbook_rules_document_type", "playbook_rules", ["document_type"]
    )
    op.create_table(
        "audit_findings",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("clause_id", sa.Uuid(), nullable=False),
        sa.Column("rule_id", sa.String(64), nullable=False),
        sa.Column("severity", sa.String(10), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("citation_text", sa.Text(), nullable=False),
        sa.Column("negotiation_tip", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["document_id", "clause_id"],
            ["clauses.document_id", "clauses.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["rule_id"], ["playbook_rules.rule_id"]),
        sa.UniqueConstraint("document_id", "clause_id", "rule_id"),
        sa.CheckConstraint(
            "severity IN ('high', 'medium', 'low')", name="ck_finding_severity"
        ),
    )
    op.create_index("ix_audit_findings_document_id", "audit_findings", ["document_id"])


def downgrade() -> None:
    op.drop_index("ix_audit_findings_document_id", table_name="audit_findings")
    op.drop_table("audit_findings")
    op.drop_index("ix_playbook_rules_document_type", table_name="playbook_rules")
    op.drop_table("playbook_rules")
    op.drop_index("ix_clauses_document_id", table_name="clauses")
    op.drop_table("clauses")
    op.drop_table("documents")
    # Leave the extension installed: it may be used by unrelated schemas.
