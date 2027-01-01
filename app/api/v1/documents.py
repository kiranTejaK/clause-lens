"""Thin synchronous HTTP adapters for the offline audit engine."""

from time import perf_counter
from typing import Annotated
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from app.api.dependencies import get_audit_repository
from app.core.filenames import FilenameValidationError
from app.schemas.contract import DocumentAuditResponse, DocumentType
from app.services.extractor import (
    MAX_UPLOAD_BYTES,
    ExtractionError,
    extract_text_from_upload,
    normalize_upload_filename,
)
from app.services.matcher import audit_contract_text
from app.services.playbook import get_rules_for_type, load_playbook
from app.services.repository import AuditRepository, AuditRepositoryError

router = APIRouter(prefix="/documents", tags=["documents"])
logger = structlog.get_logger(service="clauselens")
RepositoryDependency = Annotated[AuditRepository, Depends(get_audit_repository)]


@router.post("/audit", response_model=DocumentAuditResponse)
def audit_document(
    file: Annotated[UploadFile, File()],
    repository: RepositoryDependency,
    document_type_override: Annotated[DocumentType | None, Form()] = None,
) -> DocumentAuditResponse:
    started = perf_counter()
    content = file.file.read(MAX_UPLOAD_BYTES + 1)
    try:
        filename = normalize_upload_filename(file.filename or "")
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
    try:
        result = repository.save_audit(result, text, result.clauses)
    except FilenameValidationError as error:
        logger.info("audit_upload_rejected", reason="invalid_filename")
        raise HTTPException(status_code=422, detail=str(error)) from None
    except AuditRepositoryError:
        logger.warning("audit_storage_unavailable", operation="save")
        raise HTTPException(
            status_code=503, detail="Audit storage is unavailable.",
        ) from None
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
def get_document(
    document_id: UUID, repository: RepositoryDependency,
) -> DocumentAuditResponse:
    try:
        result = repository.get_audit(str(document_id))
    except AuditRepositoryError:
        logger.warning("audit_storage_unavailable", operation="get")
        raise HTTPException(
            status_code=503, detail="Audit storage is unavailable.",
        ) from None
    if result is None:
        raise HTTPException(status_code=404, detail="Audit result not found.")
    return result
