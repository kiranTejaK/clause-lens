import json
from pathlib import Path

import pytest

from app.services.chunker import chunk_contract_text

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures/synthetic_contracts"
EXPECTED = json.loads((FIXTURES / "expected_findings.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("filename", sorted(EXPECTED))
def test_synthetic_contracts_preserve_exact_source_and_golden_clauses(filename):
    raw_text = (FIXTURES / filename).read_text(encoding="utf-8")
    chunks = chunk_contract_text(raw_text)

    assert chunks
    assert chunks == chunk_contract_text(raw_text)
    assert [chunk.clause_index for chunk in chunks] == list(range(len(chunks)))
    assert "".join(chunk.text for chunk in chunks) == raw_text
    for chunk in chunks:
        assert raw_text[chunk.start_offset:chunk.end_offset] == chunk.text
        assert chunk.start_offset < chunk.end_offset

    for finding in EXPECTED[filename]["expected_findings"]:
        matches = [c for c in chunks if c.heading == finding["clause_heading"]]
        assert len(matches) == 1
        assert finding["source_quote"] in matches[0].text


@pytest.mark.parametrize("newline", ["\n", "\r\n", "\r"])
def test_heading_patterns_preserve_unicode_indentation_and_line_endings(newline):
    lines = [
        "A fictional preamble with café and 🏠.",
        "  1. Rent", "Rent is fixed.",
        "1.1 Deposit", "The deposit is refundable.",
        "Section 2 — Notice", "Equal notice applies.",
        "Clause 3: Access", "Appointments are required.",
        "GENERAL TERMS", "Changes require agreement.",
    ]
    text = newline.join(lines)
    chunks = chunk_contract_text(text)

    assert [c.heading for c in chunks] == [
        None, "  1. Rent", "1.1 Deposit", "Section 2 — Notice",
        "Clause 3: Access", "GENERAL TERMS",
    ]
    assert "".join(c.text for c in chunks) == text
    for chunk in chunks:
        assert text[chunk.start_offset:chunk.end_offset] == chunk.text


def test_paragraph_fallback_preserves_repeated_text_and_blank_lines():
    text = "\n  Repeated paragraph.\n\n \nRepeated paragraph.\n\nLast paragraph.  \n"
    chunks = chunk_contract_text(text)

    assert len(chunks) == 3
    assert all(chunk.heading is None for chunk in chunks)
    assert [chunk.clause_index for chunk in chunks] == [0, 1, 2]
    assert "".join(chunk.text for chunk in chunks) == text
    assert chunks[1].start_offset == text.index("Repeated paragraph.", 10)


def test_plain_text_without_boundaries_remains_one_chunk():
    text = "Ordinary text with an internal reference to Section 2.\nOne paragraph."
    [chunk] = chunk_contract_text(text)
    assert chunk.text == text
    assert chunk.heading is None
    assert (chunk.start_offset, chunk.end_offset) == (0, len(text))


@pytest.mark.parametrize("text", ["", " \t\r\n\n"])
def test_empty_text_has_no_chunks(text):
    assert chunk_contract_text(text) == []


def test_number_only_headings_and_final_heading_without_body():
    text = "1.\nFirst clause.\n1.1\nSubclause.\n2. Final heading"
    chunks = chunk_contract_text(text)
    assert [c.heading for c in chunks] == ["1.", "1.1", "2. Final heading"]
    assert "".join(c.text for c in chunks) == text


def test_non_string_input_is_rejected():
    with pytest.raises(TypeError, match="text must be a string"):
        chunk_contract_text(None)
