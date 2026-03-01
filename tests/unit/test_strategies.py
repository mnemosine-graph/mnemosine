from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from mnemosine.retrieval.formatters.base import SubgraphEntity
from mnemosine.retrieval.strategies.hybrid import HybridStrategy
from mnemosine.retrieval.strategies.khop import KHopStrategy
from mnemosine.retrieval.strategies.pcst import PCSTStrategy

SEEDS = [SubgraphEntity(id="person_mario", name="Mario", class_="Person", properties={})]

# Simulated AGE vertex agtype rows (nested properties format used by Apache AGE)
_NODE_MARIO = '{"id": 1, "label": "Person", "properties": {"id": "person_mario", "name": "Mario"}}'
_NODE_LUIGI = '{"id": 2, "label": "Person", "properties": {"id": "person_luigi", "name": "Luigi"}}'
_NODE_PEACH = '{"id": 3, "label": "Person", "properties": {"id": "person_peach", "name": "Peach"}}'

# Single-hop: mario → luigi
_KHOP_ROWS = [
    {"s": _NODE_MARIO, "r": "[]", "n": _NODE_LUIGI},
]
_EDGE_ROWS_MARIO_LUIGI = [
    {"from_id": '"person_mario"', "rel_type": '"knows"', "to_id": '"person_luigi"'},
]

# Multi-node: mario → luigi, mario → peach
_KHOP_ROWS_MULTI = [
    {"s": _NODE_MARIO, "r": "[]", "n": _NODE_LUIGI},
    {"s": _NODE_MARIO, "r": "[]", "n": _NODE_PEACH},
]
_EDGE_ROWS_MULTI = [
    {"from_id": '"person_mario"', "rel_type": '"knows"', "to_id": '"person_luigi"'},
    {"from_id": '"person_mario"', "rel_type": '"knows"', "to_id": '"person_peach"'},
    {"from_id": '"person_luigi"', "rel_type": '"worksFor"', "to_id": '"person_peach"'},
]

_KHOP_PATCH = "mnemosine.retrieval.strategies.khop.khop_query"
_FETCH_EDGES_PATCH = "mnemosine.retrieval.strategies.khop.fetch_edges_between"
_HYBRID_VEC_PATCH = "mnemosine.retrieval.strategies.hybrid.vector_search"
_PCST_KHOP_PATCH = "mnemosine.retrieval.strategies.pcst.khop_query"
_PCST_FETCH_EDGES_PATCH = "mnemosine.retrieval.strategies.pcst.fetch_edges_between"
_PCST_VEC_PATCH = "mnemosine.retrieval.strategies.pcst.vector_search"


# ──────────────────────────────────────────────
# KHop
# ──────────────────────────────────────────────


@pytest.mark.asyncio
async def test_khop_seeds_always_present() -> None:
    """Seeds must appear in the result even when DB returns no rows."""
    with (
        patch(_KHOP_PATCH, new_callable=AsyncMock, return_value=[]),
        patch(_FETCH_EDGES_PATCH, new_callable=AsyncMock, return_value=[]),
    ):
        subgraph = await KHopStrategy().retrieve("test-uuid", SEEDS, max_hops=2)
    assert any(e.id == "person_mario" for e in subgraph.entities)


@pytest.mark.asyncio
async def test_khop_returns_neighbor_entities() -> None:
    """Neighbor entities discovered via k-hop must be included in the result."""
    with (
        patch(_KHOP_PATCH, new_callable=AsyncMock, return_value=_KHOP_ROWS),
        patch(_FETCH_EDGES_PATCH, new_callable=AsyncMock, return_value=[]),
    ):
        subgraph = await KHopStrategy().retrieve("test-uuid", SEEDS, max_hops=2)
    ids = {e.id for e in subgraph.entities}
    assert "person_luigi" in ids


@pytest.mark.asyncio
async def test_khop_neighbor_has_correct_name() -> None:
    """Neighbor entity names must be parsed from AGE vertex properties."""
    with (
        patch(_KHOP_PATCH, new_callable=AsyncMock, return_value=_KHOP_ROWS),
        patch(_FETCH_EDGES_PATCH, new_callable=AsyncMock, return_value=[]),
    ):
        subgraph = await KHopStrategy().retrieve("test-uuid", SEEDS, max_hops=2)
    luigi = next(e for e in subgraph.entities if e.id == "person_luigi")
    assert luigi.name == "Luigi"


@pytest.mark.asyncio
async def test_khop_returns_relations() -> None:
    """Relations between k-hop nodes must be populated — not an empty list."""
    with (
        patch(_KHOP_PATCH, new_callable=AsyncMock, return_value=_KHOP_ROWS),
        patch(_FETCH_EDGES_PATCH, new_callable=AsyncMock, return_value=_EDGE_ROWS_MARIO_LUIGI),
    ):
        subgraph = await KHopStrategy().retrieve("test-uuid", SEEDS, max_hops=2)
    assert len(subgraph.relations) == 1
    rel = subgraph.relations[0]
    assert rel.relation == "knows"
    assert rel.from_id == "person_mario"
    assert rel.to_id == "person_luigi"


@pytest.mark.asyncio
async def test_khop_deduplicates_relations() -> None:
    """Duplicate edge rows must not produce duplicate SubgraphRelations."""
    dup_rows = _EDGE_ROWS_MARIO_LUIGI * 3
    with (
        patch(_KHOP_PATCH, new_callable=AsyncMock, return_value=_KHOP_ROWS),
        patch(_FETCH_EDGES_PATCH, new_callable=AsyncMock, return_value=dup_rows),
    ):
        subgraph = await KHopStrategy().retrieve("test-uuid", SEEDS, max_hops=2)
    assert len(subgraph.relations) == 1


@pytest.mark.asyncio
async def test_khop_parses_vertex_with_agtype_suffix() -> None:
    """AGE returns vertices with ::vertex suffix — khop must parse them correctly."""
    node_mario_suffixed = _NODE_MARIO + "::vertex"
    node_luigi_suffixed = _NODE_LUIGI + "::vertex"
    rows = [{"s": node_mario_suffixed, "r": "[]", "n": node_luigi_suffixed}]
    with (
        patch(_KHOP_PATCH, new_callable=AsyncMock, return_value=rows),
        patch(_FETCH_EDGES_PATCH, new_callable=AsyncMock, return_value=[]),
    ):
        subgraph = await KHopStrategy().retrieve("test-uuid", SEEDS, max_hops=2)
    luigi = next((e for e in subgraph.entities if e.id == "person_luigi"), None)
    assert luigi is not None, "person_luigi missing from subgraph"
    assert luigi.class_ == "Person", f"Expected 'Person', got '{luigi.class_}'"


# ──────────────────────────────────────────────
# Hybrid
# ──────────────────────────────────────────────


@pytest.mark.asyncio
async def test_hybrid_includes_relations_from_khop() -> None:
    """Hybrid strategy must propagate relations from the k-hop traversal."""
    with (
        patch(_KHOP_PATCH, new_callable=AsyncMock, return_value=_KHOP_ROWS),
        patch(_FETCH_EDGES_PATCH, new_callable=AsyncMock, return_value=_EDGE_ROWS_MARIO_LUIGI),
    ):
        subgraph = await HybridStrategy().retrieve("test-uuid", SEEDS, max_hops=2)
    assert len(subgraph.relations) >= 1
    assert any(r.relation == "knows" for r in subgraph.relations)


@pytest.mark.asyncio
async def test_hybrid_merges_vector_results_without_losing_relations() -> None:
    """Vector-similar entities added by hybrid must not wipe out existing relations."""
    vector_row = {
        "entity_id": "person_peach",
        "entity_name": "Peach",
        "entity_class": "Person",
        "similarity": 0.95,
    }
    with (
        patch(_KHOP_PATCH, new_callable=AsyncMock, return_value=_KHOP_ROWS),
        patch(_FETCH_EDGES_PATCH, new_callable=AsyncMock, return_value=_EDGE_ROWS_MARIO_LUIGI),
        patch(_HYBRID_VEC_PATCH, new_callable=AsyncMock, return_value=[vector_row]),
    ):
        subgraph = await HybridStrategy().retrieve(
            "test-uuid", SEEDS, max_hops=2, query_embedding=[0.1] * 10
        )
    ids = {e.id for e in subgraph.entities}
    assert "person_peach" in ids
    assert len(subgraph.relations) >= 1


@pytest.mark.asyncio
async def test_khop_seed_class_enriched_from_age() -> None:
    """Seeds that arrive with class_='' must be enriched with the label from AGE."""
    bare_seeds = [SubgraphEntity(id="person_mario", name="Mario", class_="", properties={})]
    with (
        patch(_KHOP_PATCH, new_callable=AsyncMock, return_value=_KHOP_ROWS),
        patch(_FETCH_EDGES_PATCH, new_callable=AsyncMock, return_value=[]),
    ):
        subgraph = await KHopStrategy().retrieve("test-uuid", bare_seeds, max_hops=2)
    mario = next(e for e in subgraph.entities if e.id == "person_mario")
    assert mario.class_ == "Person", f"Expected 'Person', got '{mario.class_}'"


@pytest.mark.asyncio
async def test_khop_seed_properties_enriched_from_age() -> None:
    """Seeds that arrive with properties={} must be enriched with properties from AGE."""
    node_with_props = (
        '{"id": 1, "label": "Person",'
        ' "properties": {"id": "person_mario", "name": "Mario", "age": 42}}'
    )
    rows = [{"s": node_with_props, "r": "[]", "n": _NODE_LUIGI}]
    bare_seeds = [SubgraphEntity(id="person_mario", name="Mario", class_="", properties={})]
    with (
        patch(_KHOP_PATCH, new_callable=AsyncMock, return_value=rows),
        patch(_FETCH_EDGES_PATCH, new_callable=AsyncMock, return_value=[]),
    ):
        subgraph = await KHopStrategy().retrieve("test-uuid", bare_seeds, max_hops=2)
    mario = next(e for e in subgraph.entities if e.id == "person_mario")
    assert mario.properties.get("age") == 42, f"Expected age=42, got {mario.properties}"


@pytest.mark.asyncio
async def test_hybrid_extra_entity_class_from_vector_search() -> None:
    """Entities added by hybrid's vector search must carry entity_class, not ''."""
    vector_row = {
        "entity_id": "person_peach",
        "entity_name": "Peach",
        "entity_class": "Princess",
        "similarity": 0.95,
    }
    with (
        patch(_KHOP_PATCH, new_callable=AsyncMock, return_value=_KHOP_ROWS),
        patch(_FETCH_EDGES_PATCH, new_callable=AsyncMock, return_value=[]),
        patch(_HYBRID_VEC_PATCH, new_callable=AsyncMock, return_value=[vector_row]),
    ):
        subgraph = await HybridStrategy().retrieve(
            "test-uuid", SEEDS, max_hops=2, query_embedding=[0.1] * 10
        )
    peach = next(e for e in subgraph.entities if e.id == "person_peach")
    assert peach.class_ == "Princess", f"Expected 'Princess', got '{peach.class_}'"


# ──────────────────────────────────────────────
# PCST
# ──────────────────────────────────────────────


@pytest.mark.asyncio
async def test_pcst_returns_seeds_when_no_edges() -> None:
    """PCST must return seed entities when the graph has no edges."""
    with (
        patch(_PCST_KHOP_PATCH, new_callable=AsyncMock, return_value=[]),
        patch(_PCST_FETCH_EDGES_PATCH, new_callable=AsyncMock, return_value=[]),
        patch(_PCST_VEC_PATCH, new_callable=AsyncMock, return_value=[]),
    ):
        subgraph = await PCSTStrategy().retrieve("test-uuid", SEEDS)
    assert any(e.id == "person_mario" for e in subgraph.entities)


@pytest.mark.asyncio
async def test_pcst_handles_multi_node_graph() -> None:
    """PCST must not crash and must return a valid subgraph with a realistic graph."""
    vector_rows = [
        {"entity_id": "person_mario", "entity_name": "Mario", "similarity": 0.9},
        {"entity_id": "person_luigi", "entity_name": "Luigi", "similarity": 0.7},
        {"entity_id": "person_peach", "entity_name": "Peach", "similarity": 0.5},
    ]
    with (
        patch(_PCST_KHOP_PATCH, new_callable=AsyncMock, return_value=_KHOP_ROWS_MULTI),
        patch(_PCST_FETCH_EDGES_PATCH, new_callable=AsyncMock, return_value=_EDGE_ROWS_MULTI),
        patch(_PCST_VEC_PATCH, new_callable=AsyncMock, return_value=vector_rows),
    ):
        subgraph = await PCSTStrategy().retrieve(
            "test-uuid", SEEDS, max_hops=3, query_embedding=[0.1] * 10
        )
    assert len(subgraph.entities) >= 1
    assert subgraph.relations is not None


@pytest.mark.asyncio
async def test_pcst_deduplicates_bidirectional_edges() -> None:
    """PCST must handle mirrored (a→b) and (b→a) edges without crashing."""
    bidir_rows = [
        {"from_id": '"person_mario"', "rel_type": '"knows"', "to_id": '"person_luigi"'},
        {"from_id": '"person_luigi"', "rel_type": '"knows"', "to_id": '"person_mario"'},
        {"from_id": '"person_mario"', "rel_type": '"knows"', "to_id": '"person_luigi"'},
    ]
    vector_rows = [
        {"entity_id": "person_mario", "entity_name": "Mario", "similarity": 0.9},
        {"entity_id": "person_luigi", "entity_name": "Luigi", "similarity": 0.8},
    ]
    with (
        patch(_PCST_KHOP_PATCH, new_callable=AsyncMock, return_value=_KHOP_ROWS),
        patch(_PCST_FETCH_EDGES_PATCH, new_callable=AsyncMock, return_value=bidir_rows),
        patch(_PCST_VEC_PATCH, new_callable=AsyncMock, return_value=vector_rows),
    ):
        subgraph = await PCSTStrategy().retrieve(
            "test-uuid", SEEDS, max_hops=2, query_embedding=[0.1] * 10
        )
    assert len(subgraph.entities) >= 1


@pytest.mark.asyncio
async def test_pcst_uses_actual_relation_types() -> None:
    """PCST relations must carry the real edge type, not the hardcoded 'related'."""
    vector_rows = [
        {"entity_id": "person_mario", "entity_name": "Mario", "similarity": 0.9},
        {"entity_id": "person_luigi", "entity_name": "Luigi", "similarity": 0.8},
    ]
    with (
        patch(_PCST_KHOP_PATCH, new_callable=AsyncMock, return_value=_KHOP_ROWS),
        patch(_PCST_FETCH_EDGES_PATCH, new_callable=AsyncMock, return_value=_EDGE_ROWS_MARIO_LUIGI),
        patch(_PCST_VEC_PATCH, new_callable=AsyncMock, return_value=vector_rows),
    ):
        subgraph = await PCSTStrategy().retrieve(
            "test-uuid", SEEDS, max_hops=2, query_embedding=[0.1] * 10
        )
    for rel in subgraph.relations:
        assert rel.relation != "related", "Expected real type, got hardcoded 'related'"
