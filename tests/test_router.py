import json

import pytest

from app.services import playbook
from app.services.matcher import audit_contract_text
from app.services.playbook import get_routing_signals, load_playbook
from app.services.router import classify_document_type


def write_playbook(path, document_type, signals, rule_id="NEW-001"):
    rule = {
        "rule_id": rule_id,
        "document_type": document_type,
        "category": "liability",
        "title": "Synthetic unlimited liability signal",
        "severity": "high",
        "keywords": ["unlimited liability"],
        "check_guidance": "Synthetic review signal only.",
        "negotiation_tip": "Discuss a mutual liability cap.",
        "routing_signals": signals,
    }
    path.write_text(json.dumps([rule]), encoding="utf-8")


def test_adding_json_file_makes_new_type_routable_and_auditable(tmp_path, monkeypatch):
    base_rules = [rule.model_dump(exclude_unset=True) for rule in load_playbook()]
    (tmp_path / "base.json").write_text(json.dumps(base_rules), encoding="utf-8")
    monkeypatch.setattr(playbook, "DEFAULT_PLAYBOOK_DIR", tmp_path)
    text = (
        "Confidentiality agreement between disclosing party and receiving party.\n"
        "Provider accepts unlimited liability."
    )
    assert classify_document_type(text) == "general_agreement"

    new_file = tmp_path / "nda.json"
    write_playbook(
        new_file, "nda",
        ["confidentiality agreement", "disclosing party", "receiving party"],
    )
    assert len(load_playbook()) == 16
    assert classify_document_type(text) == "nda"
    response = audit_contract_text("synthetic.txt", text)
    assert response.document_type == "nda"
    assert [finding.rule_id for finding in response.findings] == ["NEW-001"]
    assert response.findings[0].citation_text == text
    assert audit_contract_text("synthetic.txt", text, "nda").document_type == "nda"

    new_file.unlink()
    assert classify_document_type(text) == "general_agreement"


def test_routing_uses_configured_signals_instead_of_type_specific_python(
    tmp_path, monkeypatch,
):
    write_playbook(
        tmp_path / "custom.json", "rental_agreement", ["opaque one", "opaque two"],
    )
    monkeypatch.setattr(playbook, "DEFAULT_PLAYBOOK_DIR", tmp_path)
    assert classify_document_type(
        "Landlord and tenant agree on rent.",
    ) == "general_agreement"
    assert classify_document_type("Opaque one and opaque two.") == "rental_agreement"


def test_duplicate_normalized_signals_do_not_inflate_routing_scores(
    tmp_path, monkeypatch,
):
    write_playbook(
        tmp_path / "first.json", "custom_type", ["lock-in", "LOCK IN", "lock‑in"],
    )
    write_playbook(
        tmp_path / "second.json", "custom_type", ["lock-in"], rule_id="NEW-002",
    )
    monkeypatch.setattr(playbook, "DEFAULT_PLAYBOOK_DIR", tmp_path)
    assert get_routing_signals(load_playbook()) == {"custom_type": ("lock in",)}
    assert classify_document_type("Lock-in lock-in lock-in.") == "general_agreement"


def test_multiple_discovered_types_tie_to_fallback(tmp_path, monkeypatch):
    for index, document_type in enumerate(("alpha", "beta", "gamma")):
        write_playbook(
            tmp_path / f"{document_type}.json", document_type,
            ["shared first", "shared second"], rule_id=f"NEW-{index}",
        )
    monkeypatch.setattr(playbook, "DEFAULT_PLAYBOOK_DIR", tmp_path)
    assert classify_document_type(
        "Shared first and shared second.",
    ) == "general_agreement"


def test_no_configured_routing_signals_use_fallback(tmp_path, monkeypatch):
    write_playbook(tmp_path / "custom.json", "custom_type", [])
    monkeypatch.setattr(playbook, "DEFAULT_PLAYBOOK_DIR", tmp_path)
    assert classify_document_type(
        "Landlord tenant employer employee",
    ) == "general_agreement"


def test_discovery_rejects_duplicate_rule_ids_across_files(tmp_path):
    write_playbook(tmp_path / "a.json", "alpha", ["one", "two"])
    write_playbook(tmp_path / "b.json", "beta", ["three", "four"])
    with pytest.raises(ValueError, match="unique"):
        load_playbook(tmp_path)


def test_empty_discovery_directory_fails_visibly(tmp_path):
    with pytest.raises(ValueError, match="at least one rule"):
        load_playbook(tmp_path)
