from __future__ import annotations

from mnemosine.models.extraction import ExtractionEntity


def merge_properties(
    base: dict[str, object],
    new: dict[str, object],
) -> dict[str, object]:
    """Merge two property dicts; new values overwrite only if not None.

    Args:
        base: Existing properties.
        new: Incoming properties.

    Returns:
        Merged dict where None values in `new` do not overwrite `base`.
    """
    result = dict(base)
    for k, v in new.items():
        if v is not None:
            result[k] = v
    return result


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    dot: float = sum(x * y for x, y in zip(a, b, strict=False))
    norm_a: float = sum(x**2 for x in a) ** 0.5
    norm_b: float = sum(x**2 for x in b) ** 0.5
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return float(dot / (norm_a * norm_b))


def _find_semantic_match(
    query_vec: list[float],
    candidate_vecs: dict[str, list[float]],
    threshold: float,
) -> str | None:
    best_id: str | None = None
    best_score = 0.0
    for eid, vec in candidate_vecs.items():
        score = _cosine_similarity(query_vec, vec)
        if score > best_score:
            best_score, best_id = score, eid
    return best_id if best_score >= threshold else None


def resolve_entities(
    extracted: list[ExtractionEntity],
    existing: list[ExtractionEntity],
    similarity_threshold: float = 0.92,
    embeddings: dict[str, list[float]] | None = None,
) -> list[ExtractionEntity]:
    """Resolve extracted entities against existing ones via id match or semantic similarity.

    For each extracted entity:
    - Exact id match → merge properties into existing.
    - Semantic match (embedding cosine ≥ threshold) → merge into matched existing entity.
    - No match → add as new entity.

    Args:
        extracted: Newly extracted entities from one chunk.
        existing: Entities already in the graph (used as context).
        similarity_threshold: Cosine similarity threshold for semantic merge.
        embeddings: Optional dict of entity_id → vector for semantic matching.

    Returns:
        Merged list of all entities (existing + new).
    """
    existing_by_id: dict[str, ExtractionEntity] = {e.id: e for e in existing}
    resolved: dict[str, ExtractionEntity] = dict(existing_by_id)

    for entity in extracted:
        if entity.id in existing_by_id:
            merged_props = merge_properties(
                existing_by_id[entity.id].properties,
                entity.properties,
            )
            resolved[entity.id] = existing_by_id[entity.id].model_copy(
                update={"properties": merged_props, "description": entity.description}
            )
        elif embeddings and entity.id in embeddings:
            existing_vecs = {k: embeddings[k] for k in existing_by_id if k in embeddings}
            best_id = _find_semantic_match(
                embeddings[entity.id], existing_vecs, similarity_threshold
            )
            if best_id:
                merged_props = merge_properties(
                    existing_by_id[best_id].properties,
                    entity.properties,
                )
                resolved[best_id] = existing_by_id[best_id].model_copy(
                    update={"properties": merged_props, "description": entity.description}
                )
            else:
                resolved[entity.id] = entity
        else:
            resolved[entity.id] = entity

    return list(resolved.values())
