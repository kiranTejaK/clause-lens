import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateTable

from app.core import database
from app.models import AuditFinding, Clause, Document, PlaybookRule


@pytest.fixture
def session():
    engine = create_engine("sqlite+pysqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    database.Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def make_document():
    return Document(
        filename="synthetic.txt", document_type="rental_agreement", raw_text="Example.",
        clauses=[Clause(
            clause_index=0, heading=None, text="Example.", start_offset=0, end_offset=8,
        )],
    )


def make_rule():
    return PlaybookRule(
        rule_id="RENT-001", document_type="rental_agreement", category="lock_in",
        title="Synthetic rule", severity="high", keywords=["example"],
        check_guidance="Synthetic guidance.", negotiation_tip="Request a break option.",
    )


def make_finding(document, clause, rule):
    return AuditFinding(
        document=document, clause=clause, rule=rule, severity="high",
        rationale="Synthetic rationale.", citation_text="Example.",
        negotiation_tip="Request a break option.",
    )


def test_models_round_trip_and_document_delete_removes_dependents(session):
    document, rule = make_document(), make_rule()
    clause = document.clauses[0]
    finding = make_finding(document, clause, rule)
    session.add_all([document, rule, finding])
    session.commit()
    assert document.id is not None
    assert document.created_at is not None
    assert document.overall_risk_score is None
    assert clause.embedding is None
    assert finding.document_id == document.id
    assert finding.clause_id == clause.id
    clause.embedding = [0.1, 0.2]
    session.commit()
    session.expire_all()
    assert clause.embedding == [0.1, 0.2]
    assert finding.rule.keywords == ["example"]
    assert document.findings == [finding]
    assert clause.findings == [finding]

    session.delete(document)
    session.commit()
    assert session.scalar(select(func.count()).select_from(Clause)) == 0
    assert session.scalar(select(func.count()).select_from(AuditFinding)) == 0
    assert session.get(PlaybookRule, rule.rule_id) is not None


def test_cross_document_citations_are_rejected_by_database(session):
    first, second, rule = make_document(), make_document(), make_rule()
    session.add_all([first, second, rule])
    session.flush()
    session.add(make_finding(first, second.clauses[0], rule))
    with pytest.raises(IntegrityError):
        session.flush()
    session.rollback()


def test_duplicate_clause_indexes_are_rejected(session):
    document = make_document()
    document.clauses.append(Clause(
        clause_index=0, text="Example.", start_offset=0, end_offset=8,
    ))
    session.add(document)
    with pytest.raises(IntegrityError):
        session.flush()
    session.rollback()


def test_postgresql_ddl_uses_vector_and_jsonb_without_a_live_database():
    dialect = postgresql.dialect()
    clause_ddl = str(CreateTable(Clause.__table__).compile(dialect=dialect))
    rule_ddl = str(CreateTable(PlaybookRule.__table__).compile(dialect=dialect))
    document_ddl = str(CreateTable(Document.__table__).compile(dialect=dialect))
    assert "embedding VECTOR" in clause_ddl
    assert "keywords JSONB" in rule_ddl
    assert "TIMESTAMP WITH TIME ZONE" in document_ddl


@pytest.mark.parametrize("fail", [False, True])
def test_get_db_closes_session_and_rolls_back_uncommitted_work(
    session, monkeypatch, fail,
):
    close = Mock(wraps=session.close)
    monkeypatch.setattr(session, "close", close)
    monkeypatch.setattr(database, "SessionLocal", lambda: session)
    dependency = database.get_db()
    yielded = next(dependency)
    yielded.add(make_document())
    yielded.flush()
    if fail:
        with pytest.raises(RuntimeError, match="synthetic failure"):
            dependency.throw(RuntimeError("synthetic failure"))
    else:
        dependency.close()
    close.assert_called_once()
    assert session.scalar(select(func.count()).select_from(Document)) == 0


def test_fresh_database_import_and_get_db_do_not_connect():
    code = """
import socket
from sqlalchemy.pool import Pool

def reject(*args, **kwargs):
    raise AssertionError('Import or session construction tried to connect')

Pool.connect = reject
socket.socket.connect = reject
socket.create_connection = reject
from app.core.database import engine, get_db
from app.models import Document
assert engine.dialect.name == 'postgresql'
dependency = get_db()
assert next(dependency).is_active
dependency.close()
"""
    env = {
        **os.environ,
        "DATABASE_URL": "postgresql+psycopg://127.0.0.1:1/clauselens",
        "REDIS_URL": "redis://localhost:6379/0",
        "APP_ENV": "test", "LOG_LEVEL": "INFO",
    }
    subprocess.run(
        [sys.executable, "-c", code], env=env,
        cwd=Path(__file__).resolve().parents[1], check=True, capture_output=True,
        text=True, timeout=30,
    )
