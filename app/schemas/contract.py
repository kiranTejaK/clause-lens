"""Strict validation at contract data boundaries; source strings stay unchanged."""

import re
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

# Registered types come from playbooks; schemas enforce identifier syntax only.
DocumentType = Annotated[
    str, StringConstraints(pattern=r"^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$"),
]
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


class NumericComparison(ContractSchema):
    """Compare a named numeric capture to a threshold or another capture."""

    left_pattern: NonBlankString
    right_pattern: NonBlankString | None = None
    threshold: int | None = Field(default=None, ge=0)
    multiplier: int = Field(default=1, gt=0)

    @model_validator(mode="after")
    def validate_comparison(self) -> Self:
        if (self.right_pattern is None) == (self.threshold is None):
            raise ValueError("provide exactly one right pattern or threshold")
        for pattern in (self.left_pattern, self.right_pattern):
            if pattern is not None:
                try:
                    compiled = re.compile(pattern)
                except re.error as error:
                    raise ValueError("invalid numeric comparison pattern") from error
                if "value" not in compiled.groupindex:
                    raise ValueError("numeric patterns require a named value capture")
        return self


class RuleCondition(ContractSchema):
    """AND within a condition; alternatives in a playbook rule are ORed."""

    all_patterns: list[NonBlankString] = Field(default_factory=list)
    none_patterns: list[NonBlankString] = Field(default_factory=list)
    greater_than: list[NumericComparison] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_patterns(self) -> Self:
        if not self.all_patterns and not self.greater_than:
            raise ValueError("conditions need a positive pattern or numeric comparison")
        try:
            for pattern in [*self.all_patterns, *self.none_patterns]:
                re.compile(pattern)
        except re.error as error:
            raise ValueError("invalid rule condition pattern") from error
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
    match_conditions: list[RuleCondition] | None = Field(default=None, min_length=1)
    routing_signals: list[NonBlankString] = Field(default_factory=list)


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
