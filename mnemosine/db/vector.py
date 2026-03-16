from __future__ import annotations

import json
import re

from mnemosine.db.postgres import execute, fetch_all, fetch_one


def _merge_metadata(
    old: dict[str, list[str]],
    new: dict[str, list[str]],
) -> dict[str, list[str]]:
    """Merge two metadata dicts by taking the union of each key's array.

    Args:
        old: Existing metadata dict (keys map to lists of strings).
        new: Incoming metadata dict to merge in.

    Returns:
        New dict where each key's value is the deduplicated union of both arrays,
        preserving insertion order.
    """
    all_keys = old.keys() | new.keys()
    return {k: list(dict.fromkeys(old.get(k, []) + new.get(k, []))) for k in all_keys}


def build_search_query(
    graph_id: str,
    embedding: list[float],
    top_k: int,
    filters: dict[str, list[str]] | None = None,
) -> tuple[str, tuple[object, ...]]:
    """Build a pgvector cosine similarity search query with optional metadata filters.

    Args:
        graph_id: UUID string of the knowledge graph to search within.
        embedding: Query vector as a list of floats.
        top_k: Number of nearest neighbours to return.
        filters: Optional dict of metadata filters. Each key maps to a list of
            accepted values (OR semantics). Multiple keys are ANDed together.
            Keys must contain only alphanumeric characters and underscores.

    Returns:
        Tuple of (sql_string, params_tuple) ready for asyncpg.

    Raises:
        ValueError: If a filter key contains invalid characters.
    """
    vec_str = "[" + ",".join(str(x) for x in embedding) + "]"
    params: list[object] = [vec_str, graph_id, top_k]

    filter_sql = ""
    if filters:
        clauses: list[str] = []
        for key, values in filters.items():
            if not values:
                continue
            if not re.fullmatch(r"[a-zA-Z0-9_]+", key):
                raise ValueError(f"Invalid filter key: {key!r}")
            key_idx = len(params) + 1
            params.append(key)
            or_parts: list[str] = []
            for value in values:
                val_idx = len(params) + 1
                params.append(json.dumps([value]))
                or_parts.append(f"metadata->${key_idx} @> ${val_idx}::jsonb")
            clauses.append("(" + " OR ".join(or_parts) + ")")
        filter_sql = "\n        AND " + "\n        AND ".join(clauses)

    sql = f"""
        SELECT entity_id, entity_name, entity_class, description,
               1 - (embedding <=> $1::vector) AS similarity
        FROM mnemosine_mgmt.node_embeddings
        WHERE graph_id = $2{filter_sql}
        ORDER BY embedding <=> $1::vector
        LIMIT $3
    """
    return sql, tuple(params)


async def vector_search(
    graph_id: str,
    embedding: list[float],
    top_k: int,
    filters: dict[str, list[str]] | None = None,
) -> list[dict[str, object]]:
    """Search for the top-k most similar entities using cosine similarity.

    Args:
        graph_id: UUID string of the knowledge graph.
        embedding: Query vector.
        top_k: Number of results to return.
        filters: Optional metadata filters (see build_search_query).

    Returns:
        List of dicts with keys: entity_id, entity_name, entity_class, similarity.
    """
    sql, params = build_search_query(graph_id, embedding, top_k, filters)
    rows = await fetch_all(sql, *params)
    return [dict(r) for r in rows]


async def upsert_embedding(
    graph_id: str,
    entity_id: str,
    entity_name: str,
    entity_class: str,
    description: str,
    embedding: list[float],
    metadata: dict[str, list[str]] | None = None,
) -> None:
    """Insert or update an entity's embedding vector and metadata.

    Metadata is merged with any existing metadata using array-union per key,
    so that an entity ingested by multiple jobs accumulates all tenant values.

    Args:
        graph_id: UUID string of the knowledge graph.
        entity_id: Unique slug identifier for the entity.
        entity_name: Human-readable entity name.
        entity_class: Ontology class label for the entity.
        description: Short textual description of the entity.
        embedding: Vector representation of the entity.
        metadata: Optional dict of metadata arrays to associate with this entity.

    Note:
        The read-modify-write merge has a potential race condition if two workers
        process the same entity concurrently. This is acceptable for Phase 0 since
        Celery jobs are typically sequential per graph. A server-side JSONB merge
        expression would be needed for fully concurrent deployments.
    """
    metadata = metadata or {}

    # TODO(Phase-1): Race condition — two concurrent jobs ingesting the same entity
    # will both read the same existing_meta and one will overwrite the other's merge.
    existing_row = await fetch_one(
        "SELECT metadata FROM mnemosine_mgmt.node_embeddings WHERE graph_id=$1 AND entity_id=$2",
        graph_id,
        entity_id,
    )
    existing_meta: dict[str, list[str]] = dict(existing_row["metadata"]) if existing_row else {}
    merged_meta = _merge_metadata(existing_meta, metadata)

    vec_str = "[" + ",".join(str(x) for x in embedding) + "]"
    await execute(
        """
        INSERT INTO mnemosine_mgmt.node_embeddings
            (graph_id, entity_id, entity_name, entity_class,
             description, embedding, metadata, updated_at)
        VALUES ($1, $2, $3, $4, $5, $6::vector, $7::jsonb, now())
        ON CONFLICT (graph_id, entity_id)
        DO UPDATE SET entity_name  = EXCLUDED.entity_name,
                      entity_class = EXCLUDED.entity_class,
                      description  = EXCLUDED.description,
                      embedding    = EXCLUDED.embedding,
                      metadata     = $7::jsonb,
                      updated_at   = now()
        """,
        graph_id,
        entity_id,
        entity_name,
        entity_class,
        description,
        vec_str,
        json.dumps(merged_meta),
    )
