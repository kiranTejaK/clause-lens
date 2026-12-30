"""Conservative two-tier routing using distinct domain signals, not word counts."""

from app.schemas.contract import DocumentType, PlaybookRuleSchema
from app.services._text import contains_phrase, normalize_for_search
from app.services.playbook import get_routing_signals, load_playbook

# Each distinct configured signal contributes once, regardless of repetitions.
_MIN_SIGNALS = 2
_MIN_MARGIN = 2


def classify_document_type(
    text: str, rules: list[PlaybookRuleSchema] | None = None,
) -> DocumentType:
    normalized = normalize_for_search(text)
    signals_by_type = get_routing_signals(load_playbook() if rules is None else rules)
    scores = {
        document_type: sum(contains_phrase(normalized, word) for word in signals)
        for document_type, signals in signals_by_type.items()
        if document_type != "general_agreement" and signals
    }
    if not scores:
        return "general_agreement"
    ranked = sorted(
        scores, key=lambda document_type: (-scores[document_type], document_type),
    )
    first = ranked[0]
    runner_up_score = scores[ranked[1]] if len(ranked) > 1 else 0
    if scores[first] < _MIN_SIGNALS or scores[first] - runner_up_score < _MIN_MARGIN:
        return "general_agreement"
    return first
