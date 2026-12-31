"""Idempotent playbook metadata upserts; JSON remains the matching configuration."""

from pathlib import Path

from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.models import PlaybookRule
from app.services.playbook import load_playbook

_RULE_FIELDS = (
    "rule_id",
    "document_type",
    "category",
    "title",
    "severity",
    "keywords",
    "check_guidance",
    "negotiation_tip",
)


def seed_playbook_rules(db: Session, path: Path | None = None) -> int:
    """Upsert validated rule metadata; return processed count without committing."""
    rules = load_playbook(path)
    dialect = db.get_bind().dialect.name
    insert = {"postgresql": postgres_insert, "sqlite": sqlite_insert}.get(dialect)
    if insert is None:
        raise ValueError("playbook seeding supports PostgreSQL and SQLite")
    statement = insert(PlaybookRule).values(
        [{field: getattr(rule, field) for field in _RULE_FIELDS} for rule in rules]
    )
    statement = statement.on_conflict_do_update(
        index_elements=["rule_id"],
        set_={
            field: getattr(statement.excluded, field)
            for field in _RULE_FIELDS
            if field != "rule_id"
        },
    ).returning(PlaybookRule)
    # Refresh already-loaded ORM rows too; do not expire unrelated caller data.
    db.scalars(statement, execution_options={"populate_existing": True}).all()
    return len(rules)


def main() -> None:
    from app.core.database import SessionLocal

    with SessionLocal() as db, db.begin():
        count = seed_playbook_rules(db)
    print(f"Processed {count} playbook rules.")


if __name__ == "__main__":
    main()
