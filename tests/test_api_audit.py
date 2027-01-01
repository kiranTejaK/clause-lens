import json
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import (
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
    NumberObject,
)

from app.api.dependencies import get_audit_repository
from app.core.filenames import FilenameValidationError
from app.main import app
from app.services import extractor
from app.services.extractor import ExtractionError, extract_text_from_upload
from app.services.matcher import audit_contract_text
from app.services.store import (
    InMemoryAuditResultStore,
    clear_store,
    get_audit_result,
    get_audit_store,
    save_audit_result,
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures/synthetic_contracts"
EXPECTED = json.loads((FIXTURES / "expected_findings.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def isolated_store():
    clear_store()
    app.dependency_overrides[get_audit_repository] = get_audit_store
    yield
    app.dependency_overrides.pop(get_audit_repository, None)
    clear_store()


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


def make_pdf(*, text=None, image_only=False, encrypted=False, extra_blank_page=False):
    """Create a small synthetic PDF locally; no external sample or ML tools."""
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    if text is not None:
        font = DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        })
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
        })
        operations = ["BT /F1 12 Tf 50 750 Td"]
        for line in text.splitlines():
            escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            operations.append(f"({escaped}) Tj 0 -16 Td")
        operations.append("ET")
        stream = DecodedStreamObject()
        stream.set_data("\n".join(operations).encode("ascii"))
        page[NameObject("/Contents")] = stream
    if image_only:
        image = DecodedStreamObject()
        image.set_data(b"\xff\xff\xff")
        image.update({
            NameObject("/Type"): NameObject("/XObject"),
            NameObject("/Subtype"): NameObject("/Image"),
            NameObject("/Width"): NumberObject(1),
            NameObject("/Height"): NumberObject(1),
            NameObject("/ColorSpace"): NameObject("/DeviceRGB"),
            NameObject("/BitsPerComponent"): NumberObject(8),
        })
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/XObject"): DictionaryObject({NameObject("/Im0"): image}),
        })
        stream = DecodedStreamObject()
        stream.set_data(b"q 100 0 0 100 50 600 cm /Im0 Do Q")
        page[NameObject("/Contents")] = stream
    if extra_blank_page:
        writer.add_blank_page(width=612, height=792)
    if encrypted:
        writer.encrypt("synthetic-test-only")
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


@pytest.mark.parametrize("filename", sorted(EXPECTED))
def test_upload_golden_contract_and_retrieve_identical_result(client, filename):
    content = (FIXTURES / filename).read_bytes()
    response = client.post(
        "/api/v1/documents/audit", files={"file": (filename, content, "text/plain")},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["document_type"] == EXPECTED[filename]["document_type"]
    assert len(result["findings"]) == 3
    assert {finding["rule_id"] for finding in result["findings"]} == {
        finding["rule_id"] for finding in EXPECTED[filename]["expected_findings"]
    }
    raw_text = content.decode("utf-8")
    for chunk in result["clauses"]:
        assert raw_text[chunk["start_offset"]:chunk["end_offset"]] == chunk["text"]
    retrieved = client.get(f"/api/v1/documents/{result['id']}")
    assert retrieved.status_code == 200
    assert retrieved.json() == result


def test_unknown_document_is_not_found(client):
    response = client.get(f"/api/v1/documents/{uuid4()}")
    assert response.status_code == 404
    assert response.json() == {"detail": "Audit result not found."}


def test_malformed_document_id_is_rejected(client):
    assert client.get("/api/v1/documents/not-a-uuid").status_code == 422


@pytest.mark.parametrize(("filename", "content"), [
    ("synthetic.docx", b"Unsupported content"),
    ("synthetic.txt", b""),
    ("synthetic.pdf", b""),
    ("synthetic.txt", b" \n\t"),
    ("synthetic.txt", b"\xff\xfeInvalid UTF-8"),
    ("synthetic.pdf", b"Not a PDF"),
    ("synthetic.pdf", b"%PDF-1.7\nmalformed objects\n%%EOF"),
])
def test_invalid_uploads_return_safe_422(client, filename, content):
    response = client.post(
        "/api/v1/documents/audit", files={"file": (filename, content)},
    )
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], str)
    assert "malformed objects" not in response.text
    assert "Invalid UTF-8" not in response.text


@pytest.mark.parametrize("options", [
    {}, {"image_only": True}, {"text": "Readable text.", "extra_blank_page": True},
    {"text": "Readable text.", "encrypted": True},
])
def test_unreadable_or_encrypted_pdf_is_rejected(client, options):
    response = client.post(
        "/api/v1/documents/audit",
        files={"file": ("synthetic.pdf", make_pdf(**options), "application/pdf")},
    )
    assert response.status_code == 422


def test_text_based_pdf_is_extracted_audited_and_stored(client):
    text = (
        "RENTAL AGREEMENT\n1. Parties\nLandlord and Tenant agree.\n"
        "2. Rent Escalation\nLandlord may raise rent at its sole discretion."
    )
    content = make_pdf(text=text)
    response = client.post(
        "/api/v1/documents/audit",
        files={"file": ("synthetic.PDF", content, "application/pdf")},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["document_type"] == "rental_agreement"
    assert [finding["rule_id"] for finding in result["findings"]] == ["RENT-004"]
    extracted = extract_text_from_upload("synthetic.pdf", content)
    assert result["findings"][0]["citation_text"] in extracted
    assert client.get(f"/api/v1/documents/{result['id']}").json() == result


def test_utf8_bom_and_unicode_text_are_supported(client):
    text = "Café 🏠 — a synthetic plain-text agreement.\r\nSecond line."
    response = client.post(
        "/api/v1/documents/audit",
        files={"file": ("synthetic.TXT", text.encode("utf-8-sig"))},
    )
    assert response.status_code == 200
    assert "".join(c["text"] for c in response.json()["clauses"]) == text


def test_document_type_override_is_read_from_form(client):
    response = client.post(
        "/api/v1/documents/audit",
        files={"file": ("synthetic.txt", b"Landlord and tenant discuss rent.")},
        data={"document_type_override": "general_agreement"},
    )
    assert response.status_code == 200
    assert response.json()["document_type"] == "general_agreement"


@pytest.mark.parametrize("override", ["not_registered", "not a valid type"])
def test_invalid_override_returns_422(client, override):
    response = client.post(
        "/api/v1/documents/audit", files={"file": ("synthetic.txt", b"Some text.")},
        data={"document_type_override": override},
    )
    assert response.status_code == 422


def test_missing_upload_returns_422(client):
    assert client.post("/api/v1/documents/audit").status_code == 422


@pytest.mark.parametrize("filename", [
    "n" * 252 + ".txt",
    "/synthetic/path/" + "n" * 252 + ".txt",
])
def test_filename_over_255_characters_returns_422(client, filename):
    response = client.post(
        "/api/v1/documents/audit",
        files={"file": (filename, b"Synthetic agreement text.")},
    )
    assert response.status_code == 422
    assert response.json() == {
        "detail": "Filename must contain at most 255 characters.",
    }
    assert filename not in response.text


@pytest.mark.parametrize(("filename", "expected"), [
    ("n" * 251 + ".txt", "n" * 251 + ".txt"),
    ("é" * 251 + ".txt", "é" * 251 + ".txt"),
    ("e\u0301" * 251 + ".txt", "é" * 251 + ".txt"),
    ("/" + "synthetic-directory/" * 25 + " report.txt ", "report.txt"),
    (r"C:\synthetic\path\report.txt", "report.txt"),
])
def test_upload_uses_normalized_basename_and_character_limit(
    client, filename, expected,
):
    response = client.post(
        "/api/v1/documents/audit",
        files={"file": (filename, b"Synthetic agreement text.")},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["filename"] == expected
    assert client.get(f"/api/v1/documents/{result['id']}").json() == result


def test_extractor_reports_typed_filename_validation_error():
    with pytest.raises(ExtractionError) as error:
        extract_text_from_upload("n" * 252 + ".txt", b"Synthetic text.")
    assert error.value.code == "invalid_filename"
    assert str(error.value) == "Filename must contain at most 255 characters."


def test_repository_filename_validation_failure_is_422_not_503(client):
    class InvalidFilenameRepository:
        def save_audit(self, result, raw_text, clauses):
            raise FilenameValidationError(
                "Filename must contain at most 255 characters.",
            )

    app.dependency_overrides[get_audit_repository] = lambda: InvalidFilenameRepository()
    response = client.post(
        "/api/v1/documents/audit",
        files={"file": ("synthetic.txt", b"Synthetic agreement text.")},
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "Filename must contain at most 255 characters."


def test_file_size_limit_is_checked(client, monkeypatch):
    monkeypatch.setattr(extractor, "MAX_UPLOAD_BYTES", 8)
    response = client.post(
        "/api/v1/documents/audit", files={"file": ("synthetic.txt", b"Ninebytes")},
    )
    assert response.status_code == 422
    assert "limit" in response.json()["detail"]


def test_pdf_page_limit_is_checked(client, monkeypatch):
    monkeypatch.setattr(extractor, "MAX_PDF_PAGES", 1)
    response = client.post(
        "/api/v1/documents/audit",
        files={"file": (
            "synthetic.pdf", make_pdf(text="Text.", extra_blank_page=True),
        )},
    )
    assert response.status_code == 422
    assert "at most" in response.json()["detail"]


def test_extraction_errors_have_safe_typed_codes():
    with pytest.raises(ExtractionError) as error:
        extract_text_from_upload("synthetic.txt", b"\xff")
    assert error.value.code == "invalid_encoding"
    assert str(error.value) == "Text files must use UTF-8."


def test_store_defensive_copies_and_clear():
    result = audit_contract_text("synthetic.txt", "A synthetic agreement.")
    save_audit_result(result)
    result.filename = "changed.txt"
    stored = get_audit_result(str(result.id))
    assert stored.filename == "synthetic.txt"
    stored.clauses[0].text = "Changed only in the returned copy."
    assert get_audit_result(str(result.id)).clauses[0].text == "A synthetic agreement."
    clear_store()
    assert get_audit_result(str(result.id)) is None


def test_store_adapter_can_be_replaced_through_dependency(client):
    replacement = InMemoryAuditResultStore()
    app.dependency_overrides[get_audit_repository] = lambda: replacement
    response = client.post(
        "/api/v1/documents/audit", files={"file": ("synthetic.txt", b"Some text.")},
    )
    assert response.status_code == 200
    result = response.json()
    assert replacement.get_audit_result(result["id"]) is not None
    assert get_audit_result(result["id"]) is None
    assert client.get(f"/api/v1/documents/{result['id']}").json() == result


@pytest.mark.parametrize("extension", ["txt", "pdf"])
def test_logs_contain_metrics_but_no_contract_filename_or_parser_payload(
    client, capsys, caplog, extension,
):
    marker = "SYNTHETIC_PRIVATE_BODY_MARKER"
    private_filename = f"synthetic_private_filename_marker.{extension}"
    text = f"{marker}\nAn agreement."
    content = text.encode() if extension == "txt" else make_pdf(text=text)
    response = client.post(
        "/api/v1/documents/audit",
        files={"file": (private_filename, content)},
    )
    assert response.status_code == 200
    rejected = client.post(
        "/api/v1/documents/audit",
        files={"file": ("synthetic.pdf", b"%PDF-1.7\nPRIVATE_PARSER_PAYLOAD\n%%EOF")},
    )
    assert rejected.status_code == 422
    captured = capsys.readouterr()
    logs = captured.out + captured.err + caplog.text
    assert marker not in logs
    assert private_filename not in logs
    assert "PRIVATE_PARSER_PAYLOAD" not in logs
    events = [
        json.loads(line) for line in captured.out.splitlines() if line.startswith("{")
    ]
    [completed] = [event for event in events if event["event"] == "audit_completed"]
    assert completed["clause_count"] > 0
    assert completed["upload_bytes"] > 0
    assert completed["duration_ms"] >= 0
    assert any(event["event"] == "audit_upload_rejected" for event in events)
