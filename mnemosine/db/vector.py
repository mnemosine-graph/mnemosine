from __future__ import annotations

from mnemosine.db.postgres import execute, fetch_all


def build_search_query(
    graph_id: str,
    embedding: list[float],
    top_k: int,
) -> tuple[str, tuple[object, ...]]:
    """Build a pgvector cosine similarity search query.

    Args:
        graph_id: UUID string of the knowledge graph to search within.
        embedding: Query vector as a list of floats.
        top_k: Number of nearest neighbours to return.

    Returns:
        Tuple of (sql_string, params_tuple) ready for asyncpg.
    """
    vec_str = "[" + ",".join(str(x) for x in embedding) + "]"
    sql = """
        SELECT entity_id, entity_name, entity_class, description,
               1 - (embedding <=> $1::vector) AS similarity
        FROM mnemosine_mgmt.node_embeddings
        WHERE graph_id = $2
        ORDER BY embedding <=> $1::vector
        LIMIT $3
    """
    return sql, (vec_str, graph_id, top_k)


async def vector_search(
    graph_id: str,
    embedding: list[float],
    top_k: int,
) -> list[dict[str, object]]:
    """Search for the top-k most similar entities using cosine similarity.

    Args:
        graph_id: UUID string of the knowledge graph.
        embedding: Query vector.
        top_k: Number of results to return.

    Returns:
        List of dicts with keys: entity_id, entity_name, similarity.
    """
    sql, params = build_search_query(graph_id, embedding, top_k)
    rows = await fetch_all(sql, *params)
    return [dict(r) for r in rows]


async def upsert_embedding(
    graph_id: str,
    entity_id: str,
    entity_name: str,
    entity_class: str,
    description: str,
    embedding: list[float],
) -> None:
    """Insert or update an entity's embedding vector.

    Args:
        graph_id: UUID string of the knowledge graph.
        entity_id: Unique slug identifier for the entity.
        entity_name: Human-readable entity name.
        entity_class: Ontology class label for the entity.
        description: Short textual description of the entity.
        embedding: Vector representation of the entity.
    """
    vec_str = "[" + ",".join(str(x) for x in embedding) + "]"
    await execute(
        """
        INSERT INTO mnemosine_mgmt.node_embeddings
            (graph_id, entity_id, entity_name, entity_class, description, embedding, updated_at)
        VALUES ($1, $2, $3, $4, $5, $6::vector, now())
        ON CONFLICT (graph_id, entity_id)
        DO UPDATE SET entity_name  = EXCLUDED.entity_name,
                      entity_class = EXCLUDED.entity_class,
                      description  = EXCLUDED.description,
                      embedding    = EXCLUDED.embedding,
                      updated_at   = now()
        """,
        graph_id,
        entity_id,
        entity_name,
        entity_class,
        description,
        vec_str,
    )
