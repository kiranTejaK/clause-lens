"""Swappable audit storage; the default adapter lives in this process only."""

from threading import Lock
from typing import Protocol

from app.schemas.contract import ClauseChunk, DocumentAuditResponse


class AuditResultStore(Protocol):
    def save_audit_result(self, result: DocumentAuditResponse) -> None: ...

    def get_audit_result(self, document_id: str) -> DocumentAuditResponse | None: ...


class InMemoryAuditResultStore:
    def __init__(self) -> None:
        self._results: dict[str, DocumentAuditResponse] = {}
        self._lock = Lock()

    def save_audit_result(self, result: DocumentAuditResponse) -> None:
        with self._lock:
            self._results[str(result.id)] = result.model_copy(deep=True)

    def get_audit_result(self, document_id: str) -> DocumentAuditResponse | None:
        with self._lock:
            result = self._results.get(document_id)
            return None if result is None else result.model_copy(deep=True)

    def clear_store(self) -> None:
        with self._lock:
            self._results.clear()

    def save_audit(
        self, result: DocumentAuditResponse, raw_text: str, clauses: list[ClauseChunk],
    ) -> DocumentAuditResponse:
        self.save_audit_result(result)
        return result.model_copy(deep=True)

    def get_audit(self, document_id: str) -> DocumentAuditResponse | None:
        return self.get_audit_result(document_id)


_default_store = InMemoryAuditResultStore()


def get_audit_store() -> AuditResultStore:
    """FastAPI dependency seam; replace with a database-backed adapter later."""
    return _default_store


def save_audit_result(result: DocumentAuditResponse) -> None:
    _default_store.save_audit_result(result)


def get_audit_result(document_id: str) -> DocumentAuditResponse | None:
    return _default_store.get_audit_result(document_id)


def clear_store() -> None:
    _default_store.clear_store()
