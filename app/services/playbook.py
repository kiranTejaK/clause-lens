"""Load trusted local JSON playbooks without application or database imports."""

from pathlib import Path

from pydantic import TypeAdapter

from app.schemas.contract import PlaybookRuleSchema
from app.services._text import normalize_for_search

DEFAULT_PLAYBOOK_PATH = (
    Path(__file__).resolve().parents[2] / "fixtures/playbook/rules_v1.json"
)
DEFAULT_PLAYBOOK_DIR = DEFAULT_PLAYBOOK_PATH.parent


def load_playbook(path: Path | None = None) -> list[PlaybookRuleSchema]:
    """Discover all JSON files by default; an explicit file or directory is allowed."""
    source = DEFAULT_PLAYBOOK_DIR if path is None else Path(path)
    paths = sorted(source.glob("*.json")) if source.is_dir() else [source]
    rules = []
    for playbook_path in paths:
        file_rules = TypeAdapter(list[PlaybookRuleSchema]).validate_json(
            playbook_path.read_text(encoding="utf-8"),
        )
        if not file_rules:
            raise ValueError("playbook must contain at least one rule")
        rules.extend(file_rules)
    if not rules:
        raise ValueError("playbook must contain at least one rule")
    if len({rule.rule_id for rule in rules}) != len(rules):
        raise ValueError("playbook rule IDs must be unique")
    return rules


def get_routing_signals(
    rules: list[PlaybookRuleSchema],
) -> dict[str, tuple[str, ...]]:
    """Group and deduplicate normalized signals across all rules of each type."""
    signals_by_type: dict[str, set[str]] = {}
    for rule in rules:
        signals_by_type.setdefault(rule.document_type, set()).update(
            normalize_for_search(signal) for signal in rule.routing_signals
        )
    return {
        document_type: tuple(sorted(signals))
        for document_type, signals in sorted(signals_by_type.items())
    }


def get_rules_for_type(
    document_type: str, rules: list[PlaybookRuleSchema],
) -> list[PlaybookRuleSchema]:
    return [rule for rule in rules if rule.document_type == document_type]
