"""Offline heuristic matching with deterministic identities and exact citations."""

import re
from datetime import UTC, datetime
from typing import Literal
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import TypeAdapter

from app.schemas.contract import (
    AuditFindingSchema,
    ClauseChunk,
    DocumentAuditResponse,
    DocumentType,
    NumericComparison,
    PlaybookRuleSchema,
    RuleCondition,
)
from app.services._text import contains_phrase, normalize_for_search
from app.services.chunker import chunk_contract_text
from app.services.playbook import get_rules_for_type, load_playbook
from app.services.router import classify_document_type

_SEVERITY_WEIGHTS = {"high": 25, "medium": 12, "low": 5}


def _document_id(raw_text: str) -> UUID:
    return uuid5(NAMESPACE_URL, "clauselens:offline-document:" + raw_text)


def _clause_id(document_id: UUID, clause: ClauseChunk) -> UUID:
    return uuid5(
        document_id,
        f"clause:{clause.clause_index}:{clause.start_offset}:{clause.end_offset}",
    )


def _number(text: str, pattern: str) -> int | None:
    match = re.search(pattern, text)
    if match is None:
        return None
    value = match.group("value")
    return int(value) if value.isascii() and value.isdecimal() else None


def _compare(text: str, comparison: NumericComparison) -> bool:
    left = _number(text, comparison.left_pattern)
    right = comparison.threshold
    if comparison.right_pattern is not None:
        right = _number(text, comparison.right_pattern)
    return (
        left is not None and right is not None
        and left > right * comparison.multiplier
    )


def _condition_matches(text: str, condition: RuleCondition) -> bool:
    return (
        all(re.search(pattern, text) for pattern in condition.all_patterns)
        and not any(re.search(pattern, text) for pattern in condition.none_patterns)
        and all(_compare(text, comparison) for comparison in condition.greater_than)
    )


def _is_label_only_heading(heading: str) -> bool:
    """Keep sentence-like provisions; omit short structural labels only."""
    label = re.sub(
        r"^(?:(?:section|clause)\s+\d+(?:\.\d+)*[.):]?|"
        r"\d+(?:\.\d+)*[.)]?)[ \t]*",
        "", heading.strip(), flags=re.IGNORECASE,
    )
    if not label:
        return True
    # Sentence punctuation, obligation words, and common operative verbs make
    # a numbered line substantive even when the chunker called it a heading.
    substantive = re.search(
        r"[.!?;](?:\s|$)|\b(?:shall|must|may|will|can|cannot|is|are|has|have|"
        r"agrees?|pays?|requires?|accepts?|assigns?|applies|lasts|increases?)\b",
        label, flags=re.IGNORECASE,
    )
    return substantive is None and len(label.split()) <= 12


def match_clauses_against_playbook(
    clauses: list[ClauseChunk], rules: list[PlaybookRuleSchema], raw_text: str,
) -> list[AuditFindingSchema]:
    document_id = _document_id(raw_text)
    findings = []
    seen: set[tuple[int, str]] = set()
    chunks_by_index: dict[int, ClauseChunk] = {}
    for clause in sorted(clauses, key=lambda chunk: chunk.clause_index):
        if (
            clause.end_offset > len(raw_text)
            or raw_text[clause.start_offset:clause.end_offset] != clause.text
        ):
            raise ValueError("clause offsets must reference the exact raw source")
        previous = chunks_by_index.setdefault(clause.clause_index, clause)
        if previous != clause:
            raise ValueError("conflicting chunks share a clause index")

        # Chunker headings can contain an entire numbered operative provision.
        body = clause.text
        if clause.heading is not None:
            if not body.startswith(clause.heading):
                raise ValueError("clause heading must match the source prefix")
            if _is_label_only_heading(clause.heading):
                body = body[len(clause.heading):]
        normalized = normalize_for_search(body)
        for rule in sorted(rules, key=lambda item: item.rule_id):
            key = (clause.clause_index, rule.rule_id)
            if key in seen:
                continue
            if not any(
                contains_phrase(normalized, keyword) for keyword in rule.keywords
            ):
                continue
            if rule.match_conditions is not None and not any(
                _condition_matches(normalized, condition)
                for condition in rule.match_conditions
            ):
                continue
            clause_id = _clause_id(document_id, clause)
            findings.append(AuditFindingSchema(
                id=uuid5(clause_id, rule.rule_id), document_id=document_id,
                clause_id=clause_id, rule_id=rule.rule_id, severity=rule.severity,
                rationale=f"Review signal: {rule.title}. Offline heuristic match.",
                citation_text=raw_text[clause.start_offset:clause.end_offset],
                negotiation_tip=rule.negotiation_tip,
            ))
            seen.add(key)
    return findings


def calculate_risk_score(findings: list[AuditFindingSchema]) -> int:
    # Avoid inflation if a caller repeats a finding object or its keyword hits.
    weights: dict[tuple[UUID, UUID, str], int] = {}
    for finding in findings:
        key = (finding.document_id, finding.clause_id, finding.rule_id)
        weights[key] = max(weights.get(key, 0), _SEVERITY_WEIGHTS[finding.severity])
    return min(100, sum(weights.values()))


def audit_contract_text(
    filename: str, raw_text: str, document_type_override: str | None = None,
) -> DocumentAuditResponse:
    if not isinstance(raw_text, str) or not raw_text.strip():
        raise ValueError("audit requires non-empty readable text")
    playbook = load_playbook()
    document_type = (
        classify_document_type(raw_text, playbook) if document_type_override is None
        else TypeAdapter(DocumentType).validate_python(document_type_override)
    )
    if document_type_override is not None:
        # Validate registration here rather than making schema validation read
        # files or limiting future types to a hardcoded Literal alias.
        registered_types = tuple(sorted({rule.document_type for rule in playbook}))
        document_type = TypeAdapter(Literal[registered_types]).validate_python(
            document_type,
        )
    rules = get_rules_for_type(document_type, playbook)
    if not rules:
        raise ValueError("no playbook rules available for the selected document type")
    clauses = chunk_contract_text(raw_text)
    findings = match_clauses_against_playbook(clauses, rules, raw_text)
    return DocumentAuditResponse(
        id=_document_id(raw_text), filename=filename, document_type=document_type,
        overall_risk_score=calculate_risk_score(findings), created_at=datetime.now(UTC),
        clauses=clauses, findings=findings,
    )
