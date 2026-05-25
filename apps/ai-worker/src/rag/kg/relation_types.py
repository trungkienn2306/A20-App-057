from __future__ import annotations

import re

SEMANTIC_RELATION_TYPES: tuple[str, ...] = (
    "PART_OF",
    "APPLIES_TO",
    "REQUIRES",
    "PROHIBITS",
    "VIOLATION_LEADS_TO",
    "DEFINED_BY",
    "HAS_THRESHOLD",
    "RESPONSIBLE_FOR",
    "AMENDS",
    "RELATES_TO",
)


def normalize_relation_type(value: str) -> str:
    relation_type = re.sub(r"[^A-Z0-9]+", "_", value.upper()).strip("_")
    if relation_type in SEMANTIC_RELATION_TYPES:
        return relation_type
    return "RELATES_TO"
