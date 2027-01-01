"""Shared filename rules for uploads and the documents.filename column."""

import unicodedata

MAX_FILENAME_LENGTH = 255


class FilenameValidationError(ValueError):
    """Safe validation failure; messages never include the submitted filename."""


def normalize_filename(filename: str) -> str:
    # Interpret both path separators regardless of the host operating system.
    basename = unicodedata.normalize("NFC", filename).replace("\\", "/")
    basename = basename.rsplit("/", 1)[-1].strip()
    if basename in {"", ".", ".."} or "\x00" in basename:
        raise FilenameValidationError("A valid filename is required.")
    if len(basename) > MAX_FILENAME_LENGTH:
        raise FilenameValidationError("Filename must contain at most 255 characters.")
    return basename
