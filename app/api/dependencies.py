"""HTTP dependency composition; tests can replace persistence without Postgres."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.services.repository import AuditRepository, SqlAlchemyAuditRepository


def get_audit_repository(db: Annotated[Session, Depends(get_db)]) -> AuditRepository:
    return SqlAlchemyAuditRepository(db)
