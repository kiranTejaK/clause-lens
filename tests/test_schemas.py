import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import TypeAdapter, ValidationError

from app.schemas.contract import (
    AuditFindingSchema,
    ClauseChunk,
    DocumentAuditResponse,
    PlaybookRuleSchema,
)

RULES_PATH = Path(__file__).resolve().parents[1] / "fixtures/playbook/rules_v1.json"
RULES = json.loads(RULES_PATH.read_text(encoding="utf-8"))


def test_all_fifteen_playbook_rules_validate_without_changes():
    rules = TypeAdapter(list[PlaybookRuleSchema]).validate_python(RULES)
    assert len(rules) == 15
    assert len({rule.rule_id for rule in rules}) == 15
    assert Counter(rule.document_type for rule in rules) == {
        "rental_agreement": 5, "job_offer": 5, "general_agreement": 5,
    }
    assert [rule.model_dump(exclude_unset=True) for rule in rules] == RULES


@pytest.mark.parametrize(("field", "value"), [
    ("document_type", "not a valid identifier"),
    ("severity", "critical"),
    ("rule_id", 123),
    ("title", " \n"),
    ("category", ""),
    ("keywords", []),
    ("keywords", [123]),
    ("keywords", [" "]),
    ("unexpected", "extra"),
])
def test_invalid_playbook_values_are_rejected(field, value):
    with pytest.raises(ValidationError):
        PlaybookRuleSchema.model_validate({**RULES[0], field: value})


@pytest.mark.parametrize("changes", [
    {"clause_index": "0"}, {"clause_index": True}, {"clause_index": -1},
    {"start_offset": -1}, {"end_offset": 2}, {"end_offset": 0},
    {"text": " "}, {"heading": ""}, {"extra": "value"},
])
def test_clause_validation_rejects_coercion_and_inconsistent_offsets(changes):
    values = {"clause_index": 0, "text": "abc", "start_offset": 0, "end_offset": 3}
    with pytest.raises(ValidationError):
        ClauseChunk.model_validate({**values, **changes})


def make_response():
    document_id = uuid4()
    finding = AuditFindingSchema(
        id=uuid4(), document_id=document_id, clause_id=uuid4(), rule_id="RENT-001",
        severity="high", rationale="Synthetic rationale.", citation_text="Example.",
        negotiation_tip="Request a break option.",
    )
    return DocumentAuditResponse(
        id=document_id, filename="synthetic.txt", document_type="rental_agreement",
        created_at=datetime.now(UTC), findings=[finding], overall_risk_score=3,
    )


def test_nested_response_round_trips_as_json_with_strict_uuid_and_datetime():
    response = make_response()
    restored = DocumentAuditResponse.model_validate_json(response.model_dump_json())
    assert restored == response


@pytest.mark.parametrize("changes", [
    {"document_type": "unknown type"}, {"overall_risk_score": -1},
    {"overall_risk_score": "3"}, {"overall_risk_score": True},
    {"created_at": datetime(2027, 1, 1)},
])
def test_response_rejects_invalid_metadata(changes):
    with pytest.raises(ValidationError):
        DocumentAuditResponse.model_validate(
            {**make_response().model_dump(), **changes},
        )


def test_response_rejects_findings_from_another_document():
    values = make_response().model_dump()
    values["findings"][0]["document_id"] = uuid4()
    with pytest.raises(ValidationError, match="must belong"):
        DocumentAuditResponse.model_validate(values)


@pytest.mark.parametrize("changes", [
    {"severity": "critical"}, {"citation_text": " "}, {"rationale": 123},
    {"clause_id": "not-a-uuid"},
])
def test_finding_rejects_invalid_data(changes):
    finding = make_response().findings[0].model_dump()
    with pytest.raises(ValidationError):
        AuditFindingSchema.model_validate({**finding, **changes})
