"""Load trusted local JSON playbooks without application or database imports."""

from pathlib import Path

from pydantic import TypeAdapter

from app.schemas.contract import PlaybookRuleSchema

DEFAULT_PLAYBOOK_PATH = (
    Path(__file__).resolve().parents[2] / "fixtures/playbook/rules_v1.json"
)


def load_playbook(path: Path | None = None) -> list[PlaybookRuleSchema]:
    source = DEFAULT_PLAYBOOK_PATH if path is None else Path(path)
    rules = TypeAdapter(list[PlaybookRuleSchema]).validate_json(
        source.read_text(encoding="utf-8"),
    )
    if not rules:
        raise ValueError("playbook must contain at least one rule")
    if len({rule.rule_id for rule in rules}) != len(rules):
        raise ValueError("playbook rule IDs must be unique")
    return rules


def get_rules_for_type(
    document_type: str, rules: list[PlaybookRuleSchema],
) -> list[PlaybookRuleSchema]:
    return [rule for rule in rules if rule.document_type == document_type]
