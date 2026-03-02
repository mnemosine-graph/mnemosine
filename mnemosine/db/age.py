from __future__ import annotations

import asyncio
import json
import re
from functools import partial

import psycopg2
import psycopg2.extras

from mnemosine.config import settings

_AGTYPE_SUFFIX_RE = re.compile(r"::(vertex|edge|path)\s*$")


def _sync_execute(sql: str, params: tuple[object, ...] = ()) -> list[dict[str, object]]:
    """Execute a Cypher/AGE query synchronously via psycopg2.

    AGE requires psycopg2 because asyncpg does not natively handle AGE custom types.
    Called via run_in_executor to avoid blocking the event loop.

    Args:
        sql: SQL string (typically a cypher() call).
        params: Optional positional parameters.

    Returns:
        List of row dicts, or empty list for non-SELECT statements.
    """
    conn = psycopg2.connect(settings.database_url)
    conn.autocommit = True
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("LOAD 'age'")
            cur.execute('SET search_path = ag_catalog, "$user", public')
            cur.execute(sql, params)
            try:
                return [dict(r) for r in cur.fetchall()]
            except psycopg2.ProgrammingError:
                return []
    finally:
        conn.close()


async def age_execute(sql: str, params: tuple[object, ...] = ()) -> list[dict[str, object]]:
    """Execute an AGE/Cypher query in a thread pool executor.

    Args:
        sql: SQL string wrapping a cypher() call.
        params: Optional positional parameters.

    Returns:
        List of row dicts from the query result.
    """
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, partial(_sync_execute, sql, params))


async def create_graph(graph_id: str) -> None:
    """Create a new named AGE graph for the given graph_id.

    Args:
        graph_id: UUID string of the knowledge graph.
    """
    graph_name = _graph_name(graph_id)
    await age_execute(f"SELECT create_graph('{graph_name}')")


async def drop_graph(graph_id: str) -> None:
    """Drop the AGE named graph and all its data.

    Args:
        graph_id: UUID string of the knowledge graph.
    """
    graph_name = _graph_name(graph_id)
    await age_execute(f"SELECT drop_graph('{graph_name}', true)")


def _to_cypher_map(properties: dict[str, object]) -> str:
    """Convert a Python dict to an AGE/Cypher map literal.

    AGE requires unquoted property keys and JSON-serialised values,
    e.g. ``{id: 'p1', name: 'Mario Rossi'}`` rather than the JSON form
    ``{"id": "p1", "name": "Mario Rossi"}``.

    Args:
        properties: Mapping of property names to values.

    Returns:
        AGE-compatible map literal string.
    """
    pairs = ", ".join(f"{k}: {json.dumps(v)}" for k, v in properties.items())
    return "{" + pairs + "}"


def build_merge_entity_query(
    graph_name: str,
    entity_id: str,
    entity_class: str,
    properties: dict[str, object],
) -> tuple[str, tuple[object, ...]]:
    """Build a Cypher MERGE query for upserting an entity node.

    Args:
        graph_name: The AGE named graph (e.g. 'graph_abc123').
        entity_id: Unique slug identifier for the entity.
        entity_class: Ontology class name (PascalCase label).
        properties: Key-value properties to set on the node.

    Returns:
        Tuple of (sql_string, params_tuple).
    """
    props_cypher = _to_cypher_map(properties)
    sql = f"""
        SELECT * FROM cypher('{graph_name}', $$
            MERGE (n:{entity_class} {{id: '{entity_id}'}})
            SET n += {props_cypher}
            RETURN n
        $$) AS (n agtype)
    """
    return sql, ()


def build_merge_edge_query(
    graph_name: str,
    from_id: str,
    to_id: str,
    relation: str,
) -> tuple[str, tuple[object, ...]]:
    """Build a Cypher MERGE query for upserting a directed edge.

    Args:
        graph_name: The AGE named graph.
        from_id: Source entity id.
        to_id: Target entity id.
        relation: Relation type name (camelCase).

    Returns:
        Tuple of (sql_string, params_tuple).
    """
    sql = f"""
        SELECT * FROM cypher('{graph_name}', $$
            MATCH (a {{id: '{from_id}'}}), (b {{id: '{to_id}'}})
            MERGE (a)-[:{relation}]->(b)
            RETURN a, b
        $$) AS (a agtype, b agtype)
    """
    return sql, ()


async def merge_entity(
    graph_id: str,
    entity_id: str,
    entity_class: str,
    properties: dict[str, object],
) -> None:
    """Upsert an entity node in the AGE graph.

    Args:
        graph_id: UUID string of the knowledge graph.
        entity_id: Unique slug identifier for the entity.
        entity_class: Ontology class name (label).
        properties: Properties to set/update on the node.
    """
    graph_name = _graph_name(graph_id)
    sql, params = build_merge_entity_query(graph_name, entity_id, entity_class, properties)
    await age_execute(sql, params)


async def merge_edge(
    graph_id: str,
    from_id: str,
    to_id: str,
    relation: str,
) -> None:
    """Upsert a directed edge in the AGE graph.

    Args:
        graph_id: UUID string of the knowledge graph.
        from_id: Source entity id.
        to_id: Target entity id.
        relation: Relation type name.
    """
    graph_name = _graph_name(graph_id)
    sql, params = build_merge_edge_query(graph_name, from_id, to_id, relation)
    await age_execute(sql, params)


def build_fetch_nodes_query(
    graph_name: str,
    node_ids: list[str],
) -> tuple[str, tuple[object, ...]]:
    """Build a Cypher MATCH query to fetch nodes by their id slugs.

    Args:
        graph_name: The AGE named graph.
        node_ids: List of entity id slugs to fetch.

    Returns:
        Tuple of (sql_string, params_tuple).
    """
    ids_str = ", ".join(f"'{nid}'" for nid in node_ids)
    sql = f"""
        SELECT * FROM cypher('{graph_name}', $$
            MATCH (n)
            WHERE n.id IN [{ids_str}]
            RETURN n
        $$) AS (n agtype)
    """
    return sql, ()


async def fetch_nodes_by_ids(
    graph_id: str,
    node_ids: list[str],
) -> list[dict[str, object]]:
    """Fetch complete node data for a set of entity id slugs.

    Args:
        graph_id: UUID string of the knowledge graph.
        node_ids: List of entity id slugs to fetch.

    Returns:
        List of row dicts with key 'n' (AGE agtype string).
    """
    if not node_ids:
        return []
    graph_name = _graph_name(graph_id)
    sql, params = build_fetch_nodes_query(graph_name, node_ids)
    return await age_execute(sql, params)


async def khop_query(
    graph_id: str,
    seed_ids: list[str],
    max_hops: int,
) -> list[dict[str, object]]:
    """Return nodes and edges reachable within max_hops from any seed entity.

    Args:
        graph_id: UUID string of the knowledge graph.
        seed_ids: List of entity id slugs to start traversal from.
        max_hops: Maximum number of hops to traverse.

    Returns:
        List of row dicts with keys 's', 'r', 'n' (AGE agtype strings).
    """
    graph_name = _graph_name(graph_id)
    seeds_str = ", ".join(f"'{s}'" for s in seed_ids)
    sql = f"""
        SELECT * FROM cypher('{graph_name}', $$
            MATCH (s)-[r*1..{max_hops}]-(n)
            WHERE s.id IN [{seeds_str}]
            RETURN s, r, n
        $$) AS (s agtype, r agtype, n agtype)
    """
    return await age_execute(sql)


async def fetch_edges_between(
    graph_id: str,
    node_ids: list[str],
) -> list[dict[str, object]]:
    """Return all direct edges between a given set of nodes.

    Args:
        graph_id: UUID string of the knowledge graph.
        node_ids: List of entity id slugs whose inter-edges should be fetched.

    Returns:
        List of row dicts with keys 'from_id', 'rel_type', 'to_id' (AGE agtypes).
    """
    if not node_ids:
        return []
    graph_name = _graph_name(graph_id)
    ids_str = ", ".join(f"'{nid}'" for nid in node_ids)
    sql = f"""
        SELECT * FROM cypher('{graph_name}', $$
            MATCH (a)-[r]->(b)
            WHERE a.id IN [{ids_str}] AND b.id IN [{ids_str}]
            RETURN a.id, type(r), b.id
        $$) AS (from_id agtype, rel_type agtype, to_id agtype)
    """
    return await age_execute(sql)


_INNER_AGTYPE_RE = re.compile(r"}::(vertex|edge)")


def parse_agtype_value(raw: object) -> object:
    """Parse any AGE agtype value (scalar, vertex, edge, or path) to Python.

    Handles inner type suffixes (``::vertex``, ``::edge``) that appear inside
    path arrays, which ``json.loads`` cannot parse directly.

    Args:
        raw: Raw agtype value from psycopg2.

    Returns:
        Parsed Python object (dict, list, str, number), or the original
        string if it cannot be JSON-decoded.
    """
    if raw is None:
        return None
    s = str(raw)
    s = _AGTYPE_SUFFIX_RE.sub("", s)
    s = _INNER_AGTYPE_RE.sub("}", s)
    try:
        return json.loads(s)
    except (json.JSONDecodeError, ValueError):
        return s


def parse_agtype_vertex(raw: object) -> dict[str, object] | None:
    """Parse an AGE vertex agtype value to a Python dict.

    AGE returns vertex values as JSON objects optionally followed by a type
    annotation suffix, e.g.
    ``{"id": 1, "label": "Person", "properties": {...}}::vertex``.
    This function strips the suffix before JSON-decoding.

    Args:
        raw: Raw agtype value from psycopg2 (typically a Python string).

    Returns:
        Parsed dict, or None if raw is None or cannot be parsed as a JSON object.
    """
    if raw is None:
        return None
    s = _AGTYPE_SUFFIX_RE.sub("", str(raw))
    try:
        result = json.loads(s)
        if isinstance(result, dict):
            return result
    except (json.JSONDecodeError, TypeError):
        pass
    return None


def agtype_to_str(value: object) -> str:
    """Parse an AGE scalar agtype value to a Python string.

    AGE returns scalar property values as JSON-encoded strings, e.g.
    ``'"person_mario"'`` for a string property.  This function strips the
    JSON encoding and returns the raw string value.

    Args:
        value: Raw agtype value from psycopg2 (typically a Python string).

    Returns:
        The decoded string, or empty string for None/unparseable values.
    """
    if value is None:
        return ""
    s = str(value)
    try:
        parsed = json.loads(s)
        if isinstance(parsed, str):
            return parsed
    except (json.JSONDecodeError, ValueError):
        pass
    return s


def _graph_name(graph_id: str) -> str:
    return f"graph_{graph_id.replace('-', '_')}"
