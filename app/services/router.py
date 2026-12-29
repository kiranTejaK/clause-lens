"""Conservative two-tier routing using distinct domain signals, not word counts."""

from app.schemas.contract import DocumentType
from app.services._text import contains_phrase, normalize_for_search

# Each distinct signal contributes once; repeated boilerplate cannot inflate it.
_SIGNALS: dict[DocumentType, tuple[str, ...]] = {
    "rental_agreement": (
        "landlord", "tenant", "security deposit", "rent", "lease", "lock-in",
    ),
    "job_offer": (
        "employer", "employee", "compensation", "salary", "non-compete",
        "offer letter", "employment",
    ),
}
_MIN_SIGNALS = 2
_MIN_MARGIN = 2


def classify_document_type(text: str) -> DocumentType:
    normalized = normalize_for_search(text)
    scores = {
        document_type: sum(contains_phrase(normalized, word) for word in signals)
        for document_type, signals in _SIGNALS.items()
    }
    ranked = sorted(
        scores, key=lambda document_type: scores[document_type], reverse=True,
    )
    first, second = ranked
    if scores[first] < _MIN_SIGNALS or scores[first] - scores[second] < _MIN_MARGIN:
        return "general_agreement"
    return first
