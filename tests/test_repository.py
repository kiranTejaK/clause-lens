import json
from io import StringIO
from pathlib import Path
from uuid import uuid4

import pytest
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine, event, func, inspect, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from alembic import command
from app.api.dependencies import get_audit_repository
from app.core import config as application_config
from app.core.database import get_db
from app.core.filenames import MAX_FILENAME_LENGTH, FilenameValidationError
from app.main import app
from app.models import AuditFinding, Base, Clause, Document, PlaybookRule
from app.services.matcher import audit_contract_text
from app.services.repository import AuditRepositoryError, SqlAlchemyAuditRepository
from app.services.seed import seed_playbook_rules

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "fixtures/synthetic_contracts"


def migration_config(connection=None, output_buffer=None):
    config = Config(str(ROOT / "alembic.ini"), output_buffer=output_buffer)
    config.attributes["skip_logging"] = True
    if connection is not None:
        config.attributes["connection"] = connection
    return config


@pytest.fixture
def sqlite_engine():
    engine = create_engine(
        "sqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
        hide_parameters=True,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    # Exercise the actual initial migration, not create_all, in repository tests.
    with engine.begin() as connection:
        command.upgrade(migration_config(connection), "head")
    yield engine
    engine.dispose()


def audited_fixture(filename="rental_agreement_sample.txt"):
    raw_text = (SAMPLES / filename).read_text(encoding="utf-8")
    return raw_text, audit_contract_text(filename, raw_text)


def test_search_stored_vectors_with_sqlite(sqlite_engine):
    with Session(sqlite_engine) as db:
        repository = SqlAlchemyAuditRepository(db)
        raw, audit = audited_fixture()
        repository.save_audit(audit, raw, audit.clauses)
        rows = db.get(Document, audit.id).clauses
        for row, vector in zip(rows, ([1, 1], [0, 0], [3], [4, 0])):
            row.embedding = vector
        db.flush()
        results = repository.search_clause_embeddings(audit.id, [2, 0])
        assert [r.clause for r in results] == [audit.clauses[3], audit.clauses[0]]
        assert results[0].score == pytest.approx(1.0)
        assert repository.search_clause_embeddings(uuid4(), [2, 0]) == []


def test_seed_is_idempotent_and_updates_existing_rows(sqlite_engine, tmp_path):
    with Session(sqlite_engine) as db:
        assert seed_playbook_rules(db) == 15
        db.commit()
        assert seed_playbook_rules(db) == 15
        db.commit()
        assert db.scalar(select(func.count()).select_from(PlaybookRule)) == 15
        loaded = db.get(PlaybookRule, "RENT-001")
        rules = json.loads(
            (ROOT / "fixtures/playbook/rules_v1.json").read_text("utf-8")
        )
        rules[0]["title"] = "Updated synthetic rule title"
        rules[0]["keywords"] = ["new synthetic signal"]
        source = tmp_path / "updated.json"
        source.write_text(json.dumps(rules), encoding="utf-8")
        assert seed_playbook_rules(db, source) == 15
        assert loaded.title == "Updated synthetic rule title"
        assert loaded.keywords == ["new synthetic signal"]
        db.commit()
        assert db.scalar(select(func.count()).select_from(PlaybookRule)) == 15


def test_seeder_leaves_commit_decision_to_caller(sqlite_engine):
    with Session(sqlite_engine) as db:
        seed_playbook_rules(db)
        db.rollback()
    with Session(sqlite_engine) as db:
        assert db.scalar(select(func.count()).select_from(PlaybookRule)) == 0


@pytest.mark.parametrize(
    "filename",
    [
        "rental_agreement_sample.txt",
        "job_offer_sample.txt",
        "general_agreement_sample.txt",
    ],
)
def test_real_audit_round_trips_across_sessions(sqlite_engine, filename):
    raw_text, result = audited_fixture(filename)
    with Session(sqlite_engine) as db:
        saved = SqlAlchemyAuditRepository(db).save_audit(
            result, raw_text, result.clauses
        )
        assert saved == result
    with Session(sqlite_engine) as db:
        restored = SqlAlchemyAuditRepository(db).get_audit(str(result.id))
        assert restored == result
        assert restored.model_dump(mode="json") == result.model_dump(mode="json")
        assert db.get(Document, result.id).raw_text == raw_text
        assert all(clause.embedding is None for clause in db.scalars(select(Clause)))
        assert db.scalar(select(func.count()).select_from(PlaybookRule)) == 15


def test_resaving_audit_replaces_children_without_duplicates(sqlite_engine):
    raw_text, first = audited_fixture()
    second = audit_contract_text("synthetic-renamed.txt", raw_text)
    with Session(sqlite_engine) as db:
        repository = SqlAlchemyAuditRepository(db)
        repository.save_audit(first, raw_text, first.clauses)
        repository.save_audit(second, raw_text, second.clauses)
        assert repository.get_audit(str(first.id)) == second
        assert db.scalar(select(func.count()).select_from(Document)) == 1
        assert db.scalar(select(func.count()).select_from(Clause)) == len(
            second.clauses
        )
        assert db.scalar(select(func.count()).select_from(AuditFinding)) == 3


def test_failed_replacement_rolls_back_to_original_audit(sqlite_engine):
    raw_text, first = audited_fixture()
    with Session(sqlite_engine) as db:
        repository = SqlAlchemyAuditRepository(db)
        repository.save_audit(first, raw_text, first.clauses)
        broken = first.model_copy(deep=True)
        broken.filename = "replacement-must-not-persist.txt"
        broken.findings[0].rule_id = "NO-SUCH-RULE"
        with pytest.raises(AuditRepositoryError, match="persistence failed"):
            repository.save_audit(broken, raw_text, broken.clauses)
        assert repository.get_audit(str(first.id)) == first


@pytest.mark.parametrize("corruption", ["raw_text", "citation", "clause_id"])
def test_repository_rejects_inconsistent_source_references(sqlite_engine, corruption):
    raw_text, result = audited_fixture()
    if corruption == "raw_text":
        raw_text = "incorrect source"
    elif corruption == "citation":
        result.findings[0].citation_text = "invented citation"
    else:
        result.findings[0].clause_id = uuid4()
    with Session(sqlite_engine) as db:
        with pytest.raises(ValueError):
            SqlAlchemyAuditRepository(db).save_audit(result, raw_text, result.clauses)
        assert db.scalar(select(func.count()).select_from(Document)) == 0


def test_repository_returns_none_for_unknown_or_invalid_id(sqlite_engine):
    with Session(sqlite_engine) as db:
        repository = SqlAlchemyAuditRepository(db)
        assert repository.get_audit(str(uuid4())) is None
        assert repository.get_audit("not-a-uuid") is None


@pytest.mark.parametrize("filename", [
    "n" * 252 + ".txt",
    "C:\\synthetic\\path\\" + "n" * 252 + ".txt",
])
def test_repository_enforces_varchar_255_before_database_writes(
    sqlite_engine, filename,
):
    assert Document.__table__.c.filename.type.length == MAX_FILENAME_LENGTH == 255
    raw_text, result = audited_fixture()
    result.filename = filename
    with Session(sqlite_engine) as db:
        with pytest.raises(FilenameValidationError, match="at most 255 characters"):
            SqlAlchemyAuditRepository(db).save_audit(result, raw_text, result.clauses)
        assert db.scalar(select(func.count()).select_from(Document)) == 0
        assert db.scalar(select(func.count()).select_from(PlaybookRule)) == 0


@pytest.mark.parametrize(("filename", "expected"), [
    ("n" * 251 + ".txt", "n" * 251 + ".txt"),
    ("é" * 251 + ".txt", "é" * 251 + ".txt"),
    ("/" + "synthetic-directory/" * 25 + " report.txt ", "report.txt"),
    (r"C:\synthetic\path\report.txt", "report.txt"),
])
def test_repository_normalizes_basename_and_accepts_255_characters(
    sqlite_engine, filename, expected,
):
    raw_text, result = audited_fixture()
    result.filename = filename
    with Session(sqlite_engine) as db:
        repository = SqlAlchemyAuditRepository(db)
        saved = repository.save_audit(result, raw_text, result.clauses)
        assert saved.filename == expected
        assert result.filename == filename
        assert repository.get_audit(str(result.id)) == saved
        assert db.get(Document, result.id).filename == expected


def test_invalid_filename_replacement_preserves_existing_audit(sqlite_engine):
    raw_text, result = audited_fixture()
    invalid = result.model_copy(update={"filename": "n" * 252 + ".txt"})
    with Session(sqlite_engine) as db:
        repository = SqlAlchemyAuditRepository(db)
        repository.save_audit(result, raw_text, result.clauses)
        with pytest.raises(FilenameValidationError):
            repository.save_audit(invalid, raw_text, invalid.clauses)
        assert repository.get_audit(str(result.id)) == result


def test_get_through_sqlalchemy_repository_dependency_override(
    sqlite_engine, monkeypatch
):
    raw_text, result = audited_fixture()
    with Session(sqlite_engine) as db:
        SqlAlchemyAuditRepository(db).save_audit(result, raw_text, result.clauses)

    def provide_repository():
        with Session(sqlite_engine) as db:
            yield SqlAlchemyAuditRepository(db)

    monkeypatch.setitem(
        app.dependency_overrides, get_audit_repository, provide_repository
    )
    with TestClient(app) as client:
        response = client.get(f"/api/v1/documents/{result.id}")
        assert response.status_code == 200
        assert response.json() == result.model_dump(mode="json")
        assert client.get(f"/api/v1/documents/{uuid4()}").status_code == 404


def test_default_repository_dependency_uses_overridden_db_session(
    sqlite_engine, monkeypatch
):
    def provide_db():
        with Session(sqlite_engine) as db:
            yield db

    monkeypatch.setitem(app.dependency_overrides, get_db, provide_db)
    content = (SAMPLES / "job_offer_sample.txt").read_bytes()
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/documents/audit",
            files={"file": ("synthetic.txt", content)},
        )
        assert response.status_code == 200
        result = response.json()
        assert result["document_type"] == "job_offer"
        assert len(result["findings"]) == 3
        assert client.get(f"/api/v1/documents/{result['id']}").json() == result


def test_migration_matches_models_and_supports_downgrade(sqlite_engine):
    with sqlite_engine.begin() as connection:
        assert (
            compare_metadata(MigrationContext.configure(connection), Base.metadata)
            == []
        )
        command.downgrade(migration_config(connection), "base")
        assert inspect(connection).get_table_names() == ["alembic_version"]
        command.upgrade(migration_config(connection), "head")
        assert set(inspect(connection).get_table_names()) == {
            "alembic_version",
            "documents",
            "clauses",
            "playbook_rules",
            "audit_findings",
        }


def test_postgres_migration_renders_vector_extension_offline(monkeypatch):
    monkeypatch.setattr(
        application_config.settings,
        "database_url",
        SecretStr("postgresql+psycopg://localhost/clauselens"),
    )
    output = StringIO()
    command.upgrade(migration_config(output_buffer=output), "head", sql=True)
    sql = output.getvalue()
    assert "CREATE EXTENSION IF NOT EXISTS vector" in sql
    assert "embedding VECTOR" in sql
    assert "keywords JSONB" in sql
    for table in ("documents", "clauses", "playbook_rules", "audit_findings"):
        assert f"CREATE TABLE {table}" in sql


def test_storage_errors_return_safe_503_without_sql_payload(
    monkeypatch, capsys, caplog
):
    class UnavailableRepository:
        def get_audit(self, document_id):
            raise AuditRepositoryError("PRIVATE_DRIVER_PAYLOAD")

        def save_audit(self, result, raw_text, clauses):
            raise AuditRepositoryError("PRIVATE_DRIVER_PAYLOAD")

    monkeypatch.setitem(
        app.dependency_overrides,
        get_audit_repository,
        lambda: UnavailableRepository(),
    )
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/documents/audit",
            files={"file": ("synthetic.txt", b"Synthetic text.")},
        )
        assert response.status_code == 503
        assert client.get(f"/api/v1/documents/{uuid4()}").status_code == 503
        assert "PRIVATE_DRIVER_PAYLOAD" not in response.text
    captured = capsys.readouterr()
    assert "PRIVATE_DRIVER_PAYLOAD" not in captured.out + captured.err + caplog.text
