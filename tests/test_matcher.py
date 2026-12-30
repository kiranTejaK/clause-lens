import json
from collections import Counter
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.schemas.contract import PlaybookRuleSchema
from app.services.chunker import chunk_contract_text
from app.services.matcher import (
    audit_contract_text,
    calculate_risk_score,
    match_clauses_against_playbook,
)
from app.services.playbook import get_rules_for_type, load_playbook
from app.services.router import classify_document_type

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures/synthetic_contracts"
EXPECTED = json.loads((FIXTURES / "expected_findings.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("filename", sorted(EXPECTED))
def test_fixture_routing(filename):
    text = (FIXTURES / filename).read_text(encoding="utf-8")
    assert classify_document_type(text) == EXPECTED[filename]["document_type"]


@pytest.mark.parametrize("text", [
    "", "An agreement between two parties.", "Rent rent RENT rent.",
    "Landlord and tenant discuss employer and employee obligations.",
    "Tenant, landlord and lease; employer and employee.",
    "Parental compensation is mentioned incidentally.",
])
def test_weak_or_ambiguous_signals_use_fallback(text):
    assert classify_document_type(text) == "general_agreement"


@pytest.mark.parametrize(("text", "expected"), [
    ("LANDLORD and TENANT agree on rent.", "rental_agreement"),
    ("An employer offers an employee a salary.", "job_offer"),
])
def test_unambiguous_signals_are_case_insensitive(text, expected):
    assert classify_document_type(text) == expected


@pytest.mark.parametrize("filename", sorted(EXPECTED))
def test_golden_exact_findings_headings_citations_and_scores(filename):
    text = (FIXTURES / filename).read_text(encoding="utf-8")
    response = audit_contract_text(filename, text)
    expected = EXPECTED[filename]
    assert response.document_type == expected["document_type"]
    assert len(response.findings) == len(expected["expected_findings"]) == 3
    assert {f.rule_id for f in response.findings} == {
        f["rule_id"] for f in expected["expected_findings"]
    }
    for target in expected["expected_findings"]:
        [finding] = [f for f in response.findings if f.rule_id == target["rule_id"]]
        [chunk] = [c for c in response.clauses if c.heading == target["clause_heading"]]
        assert finding.citation_text == text[chunk.start_offset:chunk.end_offset]
        assert target["source_quote"] in finding.citation_text
        assert finding.document_id == response.id
    assert response.overall_risk_score == {
        "rental_agreement": 62, "job_offer": 75, "general_agreement": 62,
    }[response.document_type]
    repeat = audit_contract_text(filename, text)
    assert repeat.id == response.id
    assert repeat.findings == response.findings
    assert repeat.overall_risk_score == response.overall_risk_score


# Independent microcontracts exercise every rule, including the six rules not
# planted in the golden fixtures. These are illustrative text heuristics.
RULE_EXAMPLES = [
    ("RENT-001", "An 18-month lock-in applies. All remaining rent is due on exit.",
     "A 6-month lock-in applies. All remaining rent is due on exit."),
    ("RENT-002", "Tenant must give 90 days' notice; landlord gives 15 days' notice.",
     "Tenant must give 30 days' notice; landlord gives 30 days' notice."),
    ("RENT-003", "A non-refundable deposit deduction applies regardless of condition.",
     "The deposit is refundable; no non-refundable deduction applies."),
    ("RENT-004", "Landlord may raise rent at its sole discretion.",
     "Landlord may not raise rent without tenant consent."),
    ("RENT-005", "Landlord may enter at any time without notice.",
     "Entry without notice is limited to an immediate emergency."),
    ("JOB-001",
     "After employment ends, employee must not work for competitors worldwide.",
     "Employee may work for competitors after employment ends."),
    ("JOB-002",
     "Employee assigns all inventions including unrelated personal projects.",
     "Assignment includes all job duties; unrelated personal projects are excluded."),
    ("JOB-003", "The departure penalty does not decline with completed service.",
     "Training repayment covers documented costs and declines monthly."),
    ("JOB-004", "Employer may change your role at its sole discretion.",
     "Employer may change your role only with mutual written agreement."),
    ("JOB-005", "Employee must give 90 days' notice; employer gives 10 days' notice.",
     "Employee must give 30 days' notice; employer gives 30 days' notice."),
    ("GEN-001", "Client may amend terms at its sole discretion without consent.",
     "Neither party may amend terms without consent."),
    ("GEN-002", "Provider accepts unlimited liability for ordinary contractual claims.",
     "There is no unlimited liability. Each party has a mutual cap."),
    ("GEN-003", "The agreement automatically renews without an advance reminder.",
     "The agreement will not automatically renew without an advance reminder."),
    ("GEN-004", "Binding arbitration requires one-sided arbitrator selection.",
     "There is no mandatory arbitration, one-sided arbitrator selection, or venue."),
    ("GEN-005", "Additional fees follow a schedule supplied later.",
     "There are no hidden schedules or additional fees; "
     "either party has a penalty-free exit."),
]


@pytest.mark.parametrize(("rule_id", "positive", "negative"), RULE_EXAMPLES)
def test_each_rule_distinguishes_explicit_risk_from_control(
    rule_id, positive, negative,
):
    [rule] = [rule for rule in load_playbook() if rule.rule_id == rule_id]
    findings = match_clauses_against_playbook(
        chunk_contract_text(positive), [rule], positive,
    )
    assert len(findings) == 1
    assert findings[0].rule_id == rule_id
    assert findings[0].citation_text == positive
    assert not match_clauses_against_playbook(
        chunk_contract_text(negative), [rule], negative,
    )


@pytest.mark.parametrize(("text", "rule_id"), [
    ("Tenant must give 90 days' notice; landlord gives 45 days' notice.", "RENT-002"),
    ("Employee must give 30 days' notice; employer gives 15 days' notice.", "JOB-005"),
    ("A 12-month lock-in applies. All remaining rent is due.", "RENT-001"),
    ("An 18-month lock-in applies with a reasonable early exit option.", "RENT-001"),
    ("Non-compete restrictions are not specified.", "JOB-001"),
    ("The liability clause does not specify a cap.", "GEN-002"),
])
def test_threshold_boundaries_and_unknown_facts_do_not_confirm_findings(text, rule_id):
    rules = [rule for rule in load_playbook() if rule.rule_id == rule_id]
    assert not match_clauses_against_playbook(chunk_contract_text(text), rules, text)


@pytest.mark.parametrize(("rule_id", "first_party", "second_party"), [
    ("RENT-002", "Landlord", "Tenant"),
    ("JOB-005", "Employer", "Employee"),
])
@pytest.mark.parametrize(("first_days", "second_days", "expected"), [
    (15, 90, True), (30, 30, False), (90, 15, False), (15, 30, False),
])
def test_notice_giver_binding_with_both_parties_named(
    rule_id, first_party, second_party, first_days, second_days, expected,
):
    text = (
        f"{first_party} must give {second_party} {first_days} days' notice; "
        f"{second_party} must give {first_party} {second_days} days' notice."
    )
    rules = [rule for rule in load_playbook() if rule.rule_id == rule_id]
    findings = match_clauses_against_playbook(chunk_contract_text(text), rules, text)
    assert bool(findings) is expected
    if findings:
        assert findings[0].citation_text == text


@pytest.mark.parametrize(("rule_id", "first_party", "second_party"), [
    ("RENT-002", "Landlord", "Tenant"),
    ("JOB-005", "Employer", "Employee"),
])
@pytest.mark.parametrize("obligation", ["shall", "agrees to", "will"])
def test_notice_giver_binding_supports_alternative_obligations(
    rule_id, first_party, second_party, obligation,
):
    text = (
        f"{first_party} {obligation} give {second_party} 15 days' notice; "
        f"{second_party} {obligation} give {first_party} 90 days' notice."
    )
    rules = [rule for rule in load_playbook() if rule.rule_id == rule_id]
    assert match_clauses_against_playbook(chunk_contract_text(text), rules, text)


@pytest.mark.parametrize(("rule_id", "first_party", "second_party"), [
    ("RENT-002", "landlord", "tenant"),
    ("JOB-005", "employer", "employee"),
])
def test_notice_giver_binding_supports_explicit_by_party_wording(
    rule_id, first_party, second_party,
):
    text = (
        f"Notice by the {first_party} is 15 days; "
        f"notice by the {second_party} is 90 days."
    )
    rules = [rule for rule in load_playbook() if rule.rule_id == rule_id]
    assert match_clauses_against_playbook(chunk_contract_text(text), rules, text)


@pytest.mark.parametrize(("rule_id", "giver", "other", "reason"), [
    ("RENT-002", "Landlord", "Tenant", "an uncured breach"),
    ("RENT-002", "Landlord", "Tenant", "a material breach"),
    ("RENT-002", "Landlord", "Tenant", "breach"),
    ("RENT-002", "Landlord", "Tenant", "default"),
    ("RENT-002", "Landlord", "Tenant", "non-payment"),
    ("RENT-002", "Landlord", "Tenant", "cause"),
    ("JOB-005", "Employer", "Employee", "serious misconduct"),
    ("JOB-005", "Employer", "Employee", "gross misconduct"),
    ("JOB-005", "Employer", "Employee", "a material breach"),
    ("JOB-005", "Employer", "Employee", "cause"),
])
@pytest.mark.parametrize("termination", ["immediately", "without notice"])
def test_breach_only_termination_is_not_ordinary_notice_asymmetry(
    rule_id, giver, other, reason, termination,
):
    text = (
        f"{other} must give 30 days' notice for ordinary termination. "
        f"{giver} may terminate {termination} only for {reason}."
    )
    rules = [rule for rule in load_playbook() if rule.rule_id == rule_id]
    assert not match_clauses_against_playbook(chunk_contract_text(text), rules, text)


@pytest.mark.parametrize(("rule_id", "giver", "other", "reason"), [
    ("RENT-002", "Landlord", "Tenant", "uncured breach"),
    ("JOB-005", "Employer", "Employee", "serious misconduct"),
])
def test_cause_restriction_before_actor_is_not_ordinary_notice_asymmetry(
    rule_id, giver, other, reason,
):
    text = (
        f"{other} must give 30 days' notice for ordinary termination. "
        f"Only for {reason}, {giver} may terminate immediately."
    )
    rules = [rule for rule in load_playbook() if rule.rule_id == rule_id]
    assert not match_clauses_against_playbook(chunk_contract_text(text), rules, text)


@pytest.mark.parametrize(("rule_id", "giver", "other", "reason"), [
    ("RENT-002", "Landlord", "Tenant", "an uncured breach"),
    ("JOB-005", "Employer", "Employee", "serious misconduct"),
])
@pytest.mark.parametrize("ordinary", [
    "may terminate immediately",
    "may terminate without notice for convenience",
    "may terminate immediately for cause or for convenience",
])
def test_cause_provision_does_not_mask_separate_ordinary_immediate_termination(
    rule_id, giver, other, reason, ordinary,
):
    text = (
        f"{other} must give 30 days' notice for ordinary termination. "
        f"{giver} may terminate immediately only for {reason}; "
        f"{giver} {ordinary}."
    )
    rules = [rule for rule in load_playbook() if rule.rule_id == rule_id]
    findings = match_clauses_against_playbook(chunk_contract_text(text), rules, text)
    assert len(findings) == 1
    assert findings[0].citation_text == text


@pytest.mark.parametrize(("tenure", "restriction", "expected"), [
    (24, 6, False), (6, 18, True), (24, 12, False), (24, 15, True),
])
def test_non_compete_threshold_uses_restriction_duration_not_tenure(
    tenure, restriction, expected,
):
    text = (
        f"Employee has worked here for {tenure} months. After employment ends, "
        f"employee must not work for competitors for {restriction} months in this city."
    )
    rules = [rule for rule in load_playbook() if rule.rule_id == "JOB-001"]
    findings = match_clauses_against_playbook(chunk_contract_text(text), rules, text)
    assert bool(findings) is expected
    if findings:
        assert findings[0].citation_text == text


@pytest.mark.parametrize(("wording", "expected"), [
    ("The non-compete applies for 6 months.", False),
    ("The non-compete applies for 18 months.", True),
    ("The employer will restrict competitor work for 15 months.", True),
])
def test_non_compete_duration_can_follow_explicit_restriction_wording(
    wording, expected,
):
    text = (
        "Employee has worked here for 24 months. After employment ends, "
        "employee must not work for competitors in this city. " + wording
    )
    rules = [rule for rule in load_playbook() if rule.rule_id == "JOB-001"]
    findings = match_clauses_against_playbook(chunk_contract_text(text), rules, text)
    assert bool(findings) is expected


def keyword_rule(keyword="rent"):
    return PlaybookRuleSchema(
        rule_id="CUSTOM-001", document_type="general_agreement", category="example",
        title="Synthetic keyword signal", severity="low", keywords=[keyword],
        check_guidance="Synthetic test guidance.", negotiation_tip="Discuss the term.",
    )


def test_keywords_are_literal_bounded_and_phrase_aware():
    rule = keyword_rule()
    for text in ("Parental consent is needed.", "Currently reviewed."):
        assert not match_clauses_against_playbook(
            chunk_contract_text(text), [rule], text,
        )
    text = "RENT is discussed; rent is repeated."
    findings = match_clauses_against_playbook(
        chunk_contract_text(text), [rule, rule], text,
    )
    assert len(findings) == 1
    phrase = keyword_rule("non-compete")
    text = "The non‑compete clause is discussed."
    assert match_clauses_against_playbook(chunk_contract_text(text), [phrase], text)
    literal = keyword_rule("C++")
    text = "A C++ licence is discussed."
    assert match_clauses_against_playbook(chunk_contract_text(text), [literal], text)


def test_phrase_crossing_crlf_keeps_original_citation():
    text = "1. Fees\r\nAdditional\r\nfees apply."
    findings = match_clauses_against_playbook(
        chunk_contract_text(text), [keyword_rule("additional fees")], text,
    )
    assert len(findings) == 1
    assert findings[0].citation_text == text


def test_duplicate_clauses_and_keywords_yield_one_finding_per_rule_and_clause():
    text = "Rent applies."
    clauses = chunk_contract_text(text)
    findings = match_clauses_against_playbook(clauses * 2, [keyword_rule()] * 2, text)
    assert len(findings) == 1


def test_same_rule_can_match_two_distinct_clauses():
    text = "1. Payment\nRent applies.\n2. Other costs\nRent applies again."
    findings = match_clauses_against_playbook(
        chunk_contract_text(text), [keyword_rule()], text,
    )
    assert len(findings) == 2
    assert len({finding.clause_id for finding in findings}) == 2
    assert len({finding.id for finding in findings}) == 2


def test_heading_keyword_alone_is_not_evidence():
    text = "1. Rent\nNo payment term is specified."
    assert not match_clauses_against_playbook(
        chunk_contract_text(text), [keyword_rule()], text,
    )


@pytest.mark.parametrize("text", [
    "1. Landlord may raise rent at its sole discretion.",
    "1. Landlord may raise rent at its sole discretion",
    "Section 2: Landlord may raise rent at its sole discretion.",
    "Clause 3 Landlord may raise rent at its sole discretion.",
    "1. Landlord may raise rent at its sole discretion.\nOther terms are unchanged.",
])
def test_substantive_numbered_lines_remain_matching_evidence(text):
    response = audit_contract_text("synthetic.txt", text, "rental_agreement")
    [finding] = response.findings
    assert finding.rule_id == "RENT-004"
    assert finding.citation_text == text


@pytest.mark.parametrize("label", ["1. Rent Escalation", "Section 2:", "Clause 3"])
def test_label_only_headings_are_excluded_without_changing_citation_text(label):
    text = label + "\nNo substantive provision is stated."
    assert not match_clauses_against_playbook(
        chunk_contract_text(text), [keyword_rule(label)], text,
    )


@pytest.mark.parametrize(("description", "expected"), [
    ("The lease lasts 24 months with a 6-month lock-in.", False),
    ("The lease lasts 24 months with a 12-month lock-in.", False),
    ("The lease lasts 24 months with an 18-month lock-in.", True),
    ("The lease lasts 6 months with an 18-month lock-in.", True),
    ("The lease lasts 24 months with a lock-in period of 6 months.", False),
    ("The lease lasts 24 months with a lock-in period of 18 months.", True),
    ("The lock-in period is 18 months; the lease lasts 24 months.", True),
    ("The lease lasts 24 months. A lock-in applies for an unspecified duration.",
     False),
])
def test_lock_in_threshold_uses_its_own_duration(description, expected):
    # Adding the departure term makes the old, unbound duration pattern fail
    # these controls; without it, the rule would not fire for either duration.
    text = description + " All remaining rent is due on early exit."
    rules = [rule for rule in load_playbook() if rule.rule_id == "RENT-001"]
    findings = match_clauses_against_playbook(chunk_contract_text(text), rules, text)
    assert bool(findings) is expected
    if findings:
        assert findings[0].citation_text == text


def test_short_lock_in_without_departure_term_does_not_trigger():
    response = audit_contract_text(
        "synthetic.txt", "The lease lasts 24 months with a 6-month lock-in.",
        "rental_agreement",
    )
    assert not response.findings


def test_source_mismatch_rejects_a_fabricated_citation():
    clauses = chunk_contract_text("Rent applies.")
    with pytest.raises(ValueError, match="exact raw source"):
        match_clauses_against_playbook(clauses, [keyword_rule()], "Xent applies.")


def test_source_offsets_out_of_bounds_are_rejected():
    clauses = chunk_contract_text("Rent applies.")
    with pytest.raises(ValueError, match="exact raw source"):
        match_clauses_against_playbook(clauses, [keyword_rule()], "Rent")


def test_risk_score_is_zero_weighted_deduplicated_and_capped():
    assert calculate_risk_score([]) == 0
    text = "Rent applies."
    [finding] = match_clauses_against_playbook(
        chunk_contract_text(text), [keyword_rule()], text,
    )
    assert calculate_risk_score([finding]) == 5
    assert calculate_risk_score([finding] * 30) == 5
    medium = finding.model_copy(update={"rule_id": "MED", "severity": "medium"})
    high = finding.model_copy(update={"rule_id": "HIGH", "severity": "high"})
    assert calculate_risk_score([finding, medium, high]) == 42
    assert calculate_risk_score([
        high.model_copy(update={"clause_id": uuid4()}) for _ in range(10)
    ]) == 100


def test_override_selects_only_one_playbook():
    text = (FIXTURES / "rental_agreement_sample.txt").read_text(encoding="utf-8")
    response = audit_contract_text("synthetic.txt", text, "general_agreement")
    assert response.document_type == "general_agreement"
    assert all(finding.rule_id.startswith("GEN-") for finding in response.findings)


@pytest.mark.parametrize("override", ["nda", "", "RENTAL_AGREEMENT"])
def test_invalid_override_is_rejected(override):
    with pytest.raises(ValidationError):
        audit_contract_text("synthetic.txt", "Some agreement.", override)


@pytest.mark.parametrize("text", ["", " \n\t"])
def test_unreadable_empty_input_is_rejected(text):
    with pytest.raises(ValueError, match="non-empty readable text"):
        audit_contract_text("synthetic.txt", text)


def test_playbook_loader_is_independent_of_working_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    rules = load_playbook()
    assert len(rules) == 15
    assert Counter(rule.document_type for rule in rules) == {
        "rental_agreement": 5, "job_offer": 5, "general_agreement": 5,
    }
    assert len(get_rules_for_type("job_offer", rules)) == 5
    assert get_rules_for_type("missing", rules) == []


@pytest.mark.parametrize("content", ["not JSON", "[]", '[{"rule_id": "missing"}]'])
def test_invalid_playbooks_are_rejected(tmp_path, content):
    source = tmp_path / "rules.json"
    source.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError):
        load_playbook(source)


def test_duplicate_playbook_rule_ids_are_rejected(tmp_path):
    rule = keyword_rule().model_dump()
    source = tmp_path / "rules.json"
    source.write_text(json.dumps([rule, rule]), encoding="utf-8")
    with pytest.raises(ValueError, match="unique"):
        load_playbook(source)


@pytest.mark.parametrize("conditions", [
    [], [{}], [{"all_patterns": ["("]}],
    [{"greater_than": [{"left_pattern": "number", "threshold": 12}]}],
    [{"greater_than": [{"left_pattern": "(?P<value>\\d+)"}]}],
])
def test_invalid_declarative_conditions_are_rejected(conditions):
    values = keyword_rule().model_dump()
    with pytest.raises(ValidationError):
        PlaybookRuleSchema.model_validate({**values, "match_conditions": conditions})


def test_new_rule_conditions_are_data_driven_without_a_rule_id_dispatch_table():
    values = keyword_rule("service credits").model_dump()
    rule = PlaybookRuleSchema.model_validate({
        **values, "match_conditions": [{
            "all_patterns": [r"\bservice credits\b", r"\bwithheld\b"],
            "none_patterns": [r"\bnot withheld\b"],
        }],
    })
    text = "Service credits are withheld."
    assert match_clauses_against_playbook(chunk_contract_text(text), [rule], text)
    text = "Service credits are not withheld."
    assert not match_clauses_against_playbook(chunk_contract_text(text), [rule], text)
