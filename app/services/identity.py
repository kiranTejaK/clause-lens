"""Shared clause identity for offline audits and persisted finding references."""

from uuid import UUID, uuid5

from app.schemas.contract import ClauseChunk


def clause_id_for(document_id: UUID, clause: ClauseChunk) -> UUID:
    return uuid5(
        document_id,
        f"clause:{clause.clause_index}:{clause.start_offset}:{clause.end_offset}",
    )
