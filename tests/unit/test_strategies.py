from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from mnemosine.retrieval.formatters.base import SubgraphEntity
from mnemosine.retrieval.strategies.khop import KHopStrategy
from mnemosine.retrieval.strategies.pcst import PCSTStrategy

SEEDS = [SubgraphEntity(id="person_mario", name="Mario", class_="Person", properties={})]

_KHOP_PATCH = "mnemosine.retrieval.strategies.khop.age_execute"
_PCST_AGE_PATCH = "mnemosine.retrieval.strategies.pcst.age_execute"
_PCST_VEC_PATCH = "mnemosine.retrieval.strategies.pcst.vector_search"


@pytest.mark.asyncio
async def test_khop_returns_subgraph_with_seeds() -> None:
    with patch(_KHOP_PATCH, new_callable=AsyncMock, return_value=[]):
        strategy = KHopStrategy()
        subgraph = await strategy.retrieve(
            graph_id="test-uuid",
            seed_entities=SEEDS,
            max_hops=2,
            query_embedding=[0.1] * 10,
        )
    assert subgraph is not None
    assert any(e.id == "person_mario" for e in subgraph.entities)


@pytest.mark.asyncio
async def test_pcst_returns_subgraph() -> None:
    with (
        patch(_PCST_AGE_PATCH, new_callable=AsyncMock, return_value=[]),
        patch(_PCST_VEC_PATCH, new_callable=AsyncMock, return_value=[]),
    ):
        strategy = PCSTStrategy()
        subgraph = await strategy.retrieve(
            graph_id="test-uuid",
            seed_entities=SEEDS,
            max_hops=2,
            query_embedding=[0.1] * 10,
        )
    assert subgraph is not None
