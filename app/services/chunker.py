"""Deterministic plain-text segmentation without rewriting source characters."""

import re

from app.schemas.contract import ClauseChunk

_NUMBERED_HEADING = re.compile(
    r"^(?:\d+(?:\.\d+)+(?:[.)])?|\d+[.)])(?:[ \t]+\S.*)?$"
)
_NAMED_HEADING = re.compile(
    r"^(?:Section|Clause)[ \t]+\d+(?:\.\d+)*[.):\-]?(?:[ \t]+\S.*)?$",
    re.IGNORECASE,
)


def _is_heading(line: str) -> bool:
    candidate = line.strip()
    if _NUMBERED_HEADING.fullmatch(candidate) or _NAMED_HEADING.fullmatch(candidate):
        return True
    return (
        candidate.isupper()
        and len(candidate) <= 100
        and len(candidate.split()) <= 12
        and not candidate.endswith((".", "!", "?"))
    )


def chunk_contract_text(text: str) -> list[ClauseChunk]:
    """Return zero-based chunks with exact Python string offsets.

    Heading lines start chunks, including numbered subclauses. Any preamble is
    kept as its own chunk. When no headings exist, blank lines divide paragraphs.
    Separator whitespace stays in the preceding chunk. Headings retain their
    original indentation but exclude line terminators. This is a text heuristic,
    not a PDF parser or an interpretation of legal clause hierarchy.
    """
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    if not text.strip():
        return []

    headings: dict[int, str] = {}
    paragraph_starts = [0]
    offset = 0
    in_paragraph = False
    seen_content = False
    for line in text.splitlines(keepends=True):
        if _is_heading(line):
            headings[offset] = line.rstrip("\r\n")
        if line.strip():
            if seen_content and not in_paragraph:
                paragraph_starts.append(offset)
            in_paragraph = True
            seen_content = True
        else:
            in_paragraph = False
        offset += len(line)

    starts = sorted({0, *headings}) if headings else paragraph_starts
    chunks = []
    for start, end in zip(starts, [*starts[1:], len(text)], strict=True):
        source = text[start:end]
        if source.strip():
            chunks.append(
                ClauseChunk(
                    clause_index=len(chunks),
                    heading=headings.get(start),
                    text=source,
                    start_offset=start,
                    end_offset=end,
                )
            )
    return chunks
