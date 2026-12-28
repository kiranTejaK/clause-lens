"""Strict validation at contract data boundaries; source strings stay unchanged."""

from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

DocumentType = Literal["rental_agreement", "job_offer", "general_agreement"]
Severity = Literal["high", "medium", "low"]
NonBlankString = Annotated[str, StringConstraints(min_length=1, pattern=r"\S")]


class ContractSchema(BaseModel):
    model_config = ConfigDict(
        strict=True, extra="forbid", from_attributes=True, hide_input_in_errors=True,
    )


class ClauseChunk(ContractSchema):
    """Text includes its heading and whitespace; offsets are [start, end)."""

    clause_index: int = Field(ge=0)
    heading: NonBlankString | None = None
    text: NonBlankString = Field(repr=False)
    start_offset: int = Field(ge=0)
    end_offset: int = Field(gt=0)

    @model_validator(mode="after")
    def validate_offsets(self) -> Self:
        if self.end_offset - self.start_offset != len(self.text):
            raise ValueError("offset span must equal the source text length")
        return self


class PlaybookRuleSchema(ContractSchema):
    rule_id: NonBlankString
    document_type: DocumentType
    category: NonBlankString
    title: NonBlankString
    severity: Severity
    keywords: list[NonBlankString] = Field(min_length=1)
    check_guidance: NonBlankString
    negotiation_tip: NonBlankString


class AuditFindingSchema(ContractSchema):
    id: UUID
    document_id: UUID
    clause_id: UUID
    rule_id: NonBlankString
    severity: Severity
    rationale: NonBlankString = Field(repr=False)
    citation_text: NonBlankString = Field(repr=False)
    negotiation_tip: NonBlankString = Field(repr=False)


class DocumentAuditResponse(ContractSchema):
    id: UUID
    filename: NonBlankString = Field(repr=False)
    document_type: DocumentType
    overall_risk_score: int | None = Field(default=None, ge=0)
    created_at: AwareDatetime
    clauses: list[ClauseChunk] = Field(default_factory=list)
    findings: list[AuditFindingSchema] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_finding_ownership(self) -> Self:
        if any(finding.document_id != self.id for finding in self.findings):
            raise ValueError("findings must belong to the response document")
        return self
