from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from mnemosine.retrieval.seeder import get_seed_entities

_VEC_PATCH = "mnemosine.retrieval.seeder.vector_search"


@pytest.mark.asyncio
async def test_seeder_populates_class_from_vector_search() -> None:
    """get_seed_entities must use entity_class returned by vector_search."""
    rows = [
        {"entity_id": "person_mario", "entity_name": "Mario", "entity_class": "Person"},
    ]
    with patch(_VEC_PATCH, new_callable=AsyncMock, return_value=rows):
        seeds = await get_seed_entities("test-uuid", [0.1] * 10, top_k=1)

    assert len(seeds) == 1
    assert seeds[0].class_ == "Person"


@pytest.mark.asyncio
async def test_seeder_empty_class_when_vector_search_returns_empty_string() -> None:
    """entity_class '' in vector_search must yield class_ '' in the entity."""
    rows = [
        {"entity_id": "person_luigi", "entity_name": "Luigi", "entity_class": ""},
    ]
    with patch(_VEC_PATCH, new_callable=AsyncMock, return_value=rows):
        seeds = await get_seed_entities("test-uuid", [0.1] * 10, top_k=1)

    assert seeds[0].class_ == ""
