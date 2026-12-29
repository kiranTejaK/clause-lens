"""Search normalization only; callers keep immutable source text for citations."""

import re
import unicodedata


def normalize_for_search(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    text = text.translate(str.maketrans("‐‑‒–—−’‘", "------''"))
    text = text.replace("-", " ")
    return " ".join(text.split())


def contains_phrase(text: str, phrase: str) -> bool:
    normalized = normalize_for_search(phrase)
    return bool(re.search(r"(?<!\w)" + re.escape(normalized) + r"(?!\w)", text))
