"""Neutral-wording guard (spec 4.6 / 9.2). Generated text must never contain these terms."""

from __future__ import annotations

import re

BANNED_TERMS: tuple[str, ...] = (
    "buy",
    "sell",
    "target",
    "sure-shot",
    "sure shot",
    "recommend",
    "institution",
)
_PATTERN = re.compile(r"\b(" + "|".join(re.escape(term) for term in BANNED_TERMS) + r")", re.IGNORECASE)


def find_banned_terms(text: str) -> list[str]:
    """Return the banned term prefixes found in `text` (sorted, lower-case, unique)."""
    return sorted({match.group(1).lower() for match in _PATTERN.finditer(text)})
