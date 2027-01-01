"""Extract readable upload text without OCR, service calls, or content logging."""

from io import BytesIO
from pathlib import PurePath

from pypdf import PdfReader

from app.core.filenames import FilenameValidationError, normalize_filename

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_PDF_PAGES = 100


class ExtractionError(ValueError):
    """A safe, public error message and stable code, without parser diagnostics."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(message)


def normalize_upload_filename(filename: str) -> str:
    try:
        return normalize_filename(filename)
    except FilenameValidationError as error:
        raise ExtractionError("invalid_filename", str(error)) from None


def extract_text_from_upload(filename: str, content: bytes) -> str:
    filename = normalize_upload_filename(filename)
    extension = PurePath(filename).suffix.lower()
    if extension not in {".txt", ".pdf"}:
        raise ExtractionError(
            "unsupported_extension", "Only .txt and .pdf are supported.",
        )
    if not content:
        raise ExtractionError("empty_file", "The uploaded file is empty.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise ExtractionError("file_too_large", "The upload exceeds the 5 MiB limit.")

    if extension == ".txt":
        try:
            # Accept an optional UTF-8 BOM; otherwise preserve decoded text.
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise ExtractionError(
                "invalid_encoding", "Text files must use UTF-8.",
            ) from None
    else:
        try:
            reader = PdfReader(BytesIO(content), strict=True)
            if reader.is_encrypted:
                raise ExtractionError(
                    "encrypted_pdf", "Encrypted PDFs are not supported.",
                )
            if len(reader.pages) > MAX_PDF_PAGES:
                raise ExtractionError(
                    "too_many_pages", "PDFs may contain at most 100 pages.",
                )
            pages = [page.extract_text() or "" for page in reader.pages]
            # A partially scanned document must not appear to have been fully
            # audited. Blank pages are conservatively treated as unreadable too.
            if not pages or any(not page.strip() for page in pages):
                raise ExtractionError(
                    "no_extractable_text",
                    "Every PDF page must contain readable text; OCR is not supported.",
                )
            text = "\n\n".join(pages)
        except ExtractionError:
            raise
        except Exception:
            # PDF libraries raise several exception types for malformed objects.
            # Never expose parser messages, which can contain document fragments.
            raise ExtractionError("invalid_pdf", "The PDF could not be read.") from None

    if not text.strip():
        raise ExtractionError(
            "no_extractable_text", "The file contains no readable text.",
        )
    return text
