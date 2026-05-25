from __future__ import annotations

from src.rag.kg.ids import make_entity_id, normalize_key


def normalize_entity_name(name: str) -> str:
    return normalize_key(name)


def entity_id_for(name: str, entity_type: str) -> str:
    return make_entity_id(name, entity_type)
