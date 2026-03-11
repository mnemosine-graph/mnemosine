from __future__ import annotations

import structlog

from mnemosine.db.age import merge_edge, merge_entity
from mnemosine.db.vector import upsert_embedding
from mnemosine.models.extraction import ExtractionOutput

logger = structlog.get_logger()


async def write_extraction(
    graph_id: str,
    output: ExtractionOutput,
    embeddings: dict[str, list[float]],
) -> dict[str, int]:
    """Persist extracted entities and relations to AGE and pgvector.

    Args:
        graph_id: UUID string of the target knowledge graph.
        output: Validated extraction result with entities and relations.
        embeddings: Dict of entity_id → embedding vector.

    Returns:
        Dict with keys 'entities_created' and 'relations_created'.
    """
    entities_created = 0
    relations_created = 0

    for entity in output.entities:
        props: dict[str, object] = {
            "id": entity.id,
            "name": entity.name,
            "_description": entity.description,
            **entity.properties,
        }
        await merge_entity(graph_id, entity.id, entity.class_, props)
        entities_created += 1

        if entity.id in embeddings:
            await upsert_embedding(
                graph_id,
                entity.id,
                entity.name,
                entity.class_,
                entity.description,
                embeddings[entity.id],
            )

    for relation in output.relations:
        await merge_edge(graph_id, relation.from_id, relation.to_id, relation.relation)
        relations_created += 1

    logger.info(
        "write_extraction.done",
        graph_id=graph_id,
        entities_created=entities_created,
        relations_created=relations_created,
    )
    return {"entities_created": entities_created, "relations_created": relations_created}
