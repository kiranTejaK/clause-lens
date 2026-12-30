"""Thin synchronous HTTP adapters for the offline audit engine."""

from time import perf_counter
from typing import Annotated
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from app.schemas.contract import DocumentAuditResponse, DocumentType
from app.services.extractor import (
    MAX_UPLOAD_BYTES,
    ExtractionError,
    extract_text_from_upload,
)
from app.services.matcher import audit_contract_text
from app.services.playbook import get_rules_for_type, load_playbook
from app.services.store import AuditResultStore, get_audit_store

router = APIRouter(prefix="/documents", tags=["documents"])
logger = structlog.get_logger(service="clauselens")
StoreDependency = Annotated[AuditResultStore, Depends(get_audit_store)]


@router.post("/audit", response_model=DocumentAuditResponse)
def audit_document(
    file: Annotated[UploadFile, File()],
    store: StoreDependency,
    document_type_override: Annotated[DocumentType | None, Form()] = None,
) -> DocumentAuditResponse:
    started = perf_counter()
    content = file.file.read(MAX_UPLOAD_BYTES + 1)
    filename = file.filename or ""
    try:
        text = extract_text_from_upload(filename, content)
    except ExtractionError as error:
        logger.info(
            "audit_upload_rejected", reason=error.code, upload_bytes=len(content),
        )
        raise HTTPException(status_code=422, detail=str(error)) from None

    # Check user overrides separately: corrupt playbook/configuration errors must
    # not be disguised as a client validation error by catching ValueError.
    if document_type_override is not None and not get_rules_for_type(
        document_type_override, load_playbook(),
    ):
        logger.info("audit_upload_rejected", reason="unknown_document_type")
        raise HTTPException(
            status_code=422, detail="The document type is not registered.",
        )

    result = audit_contract_text(filename, text, document_type_override)
    store.save_audit_result(result)
    logger.info(
        "audit_completed",
        document_id=str(result.id),
        document_type=result.document_type,
        upload_bytes=len(content),
        clause_count=len(result.clauses),
        finding_count=len(result.findings),
        risk_score=result.overall_risk_score,
        duration_ms=round((perf_counter() - started) * 1000, 2),
    )
    return result


@router.get("/{document_id}", response_model=DocumentAuditResponse)
def get_document(document_id: UUID, store: StoreDependency) -> DocumentAuditResponse:
    result = store.get_audit_result(str(document_id))
    if result is None:
        raise HTTPException(status_code=404, detail="Audit result not found.")
    return result
