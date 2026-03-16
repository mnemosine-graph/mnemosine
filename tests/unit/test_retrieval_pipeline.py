from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from mnemosine.models.query import QueryOptions, QueryRequest
from mnemosine.retrieval.formatters.base import Subgraph, SubgraphEntity


@pytest.mark.asyncio
async def test_run_retrieval_returns_response() -> None:
    mock_subgraph = Subgraph(
        entities=[SubgraphEntity(id="e1", name="Mario", class_="Person", properties={})],
        relations=[],
    )

    with (
        patch("mnemosine.retrieval.pipeline.LLMClient") as mock_llm_cls,
        patch(
            "mnemosine.retrieval.pipeline.get_seed_entities",
            new_callable=AsyncMock,
            return_value=mock_subgraph.entities,
        ),
        patch("mnemosine.retrieval.pipeline.HybridStrategy") as mock_strat_cls,
        patch(
            "mnemosine.retrieval.pipeline.fetch_nodes_by_ids",
            new_callable=AsyncMock,
            return_value=[],
        ),
        patch("litellm.acompletion", new_callable=AsyncMock) as mock_completion,
    ):
        mock_strat = AsyncMock()
        mock_strat.retrieve = AsyncMock(return_value=mock_subgraph)
        mock_strat_cls.return_value = mock_strat

        mock_llm = AsyncMock()
        mock_llm.embed.return_value = [0.1] * 10
        mock_llm_cls.return_value = mock_llm

        mock_response = MagicMock()
        mock_response.choices[0].message.content = "Mario è una persona."
        mock_completion.return_value = mock_response

        from mnemosine.retrieval.pipeline import run_retrieval

        req = QueryRequest(query="chi è Mario?", strategy="hybrid")
        response = await run_retrieval(
            graph_id="test-uuid",
            request=req,
            llm_config_dict={
                "extraction": {
                    "provider": "openai",
                    "base_url": "http://x",
                    "model": "gpt-4o-mini",
                    "api_key": "k",
                },
                "embedding": {
                    "provider": "openai",
                    "base_url": "http://x",
                    "model": "text-embedding-3-small",
                    "api_key": "k",
                },
            },
        )

    assert response.subgraph is not None
    assert response.sources == ["e1"]


_FETCH_NODES_PATCH = "mnemosine.retrieval.pipeline.fetch_nodes_by_ids"

_AGE_MARIO = (
    '{"id": 1, "label": "Person", "properties": {"id": "person_mario", "name": "Mario", "age": 42}}'
)


@pytest.mark.asyncio
async def test_enrich_fills_class_for_isolated_seed() -> None:
    """Entity with class_='' must receive class_ from AGE after enrich."""
    from mnemosine.retrieval.pipeline import _enrich_incomplete_entities

    entity = SubgraphEntity(id="person_mario", name="Mario", class_="", properties={})
    subgraph = Subgraph(entities=[entity], relations=[])

    with patch(_FETCH_NODES_PATCH, new_callable=AsyncMock, return_value=[{"n": _AGE_MARIO}]):
        await _enrich_incomplete_entities("test-uuid", subgraph)

    assert entity.class_ == "Person"


@pytest.mark.asyncio
async def test_enrich_fills_properties_for_isolated_seed() -> None:
    """Entity with properties={} must receive properties from AGE after enrich."""
    from mnemosine.retrieval.pipeline import _enrich_incomplete_entities

    entity = SubgraphEntity(id="person_mario", name="Mario", class_="", properties={})
    subgraph = Subgraph(entities=[entity], relations=[])

    with patch(_FETCH_NODES_PATCH, new_callable=AsyncMock, return_value=[{"n": _AGE_MARIO}]):
        await _enrich_incomplete_entities("test-uuid", subgraph)

    assert entity.properties.get("age") == 42


@pytest.mark.asyncio
async def test_enrich_fills_class_with_vertex_suffix() -> None:
    """AGE returns vertex agtypes with ::vertex suffix — enrich must strip it and parse."""
    from mnemosine.retrieval.pipeline import _enrich_incomplete_entities

    entity = SubgraphEntity(id="person_mario", name="Mario", class_="", properties={})
    subgraph = Subgraph(entities=[entity], relations=[])

    age_row_with_suffix = _AGE_MARIO + "::vertex"
    with patch(
        _FETCH_NODES_PATCH, new_callable=AsyncMock, return_value=[{"n": age_row_with_suffix}]
    ):
        await _enrich_incomplete_entities("test-uuid", subgraph)

    assert entity.class_ == "Person"
    assert entity.properties.get("age") == 42


@pytest.mark.asyncio
async def test_enrich_skips_age_call_when_all_entities_complete() -> None:
    """No AGE query must be issued when every entity already has class_ and properties."""
    from mnemosine.retrieval.pipeline import _enrich_incomplete_entities

    entity = SubgraphEntity(
        id="person_mario", name="Mario", class_="Person", properties={"age": 42}
    )
    subgraph = Subgraph(entities=[entity], relations=[])

    with patch(_FETCH_NODES_PATCH, new_callable=AsyncMock) as mock_fetch:
        await _enrich_incomplete_entities("test-uuid", subgraph)

    mock_fetch.assert_not_called()


@pytest.mark.asyncio
async def test_run_retrieval_applies_filter_to_subgraph() -> None:
    """Entities not matching filters are removed from sources."""
    e_acme = SubgraphEntity(id="e1", name="A", class_="T", properties={"tenant": ["acme"]})
    e_globex = SubgraphEntity(id="e2", name="B", class_="T", properties={"tenant": ["globex"]})
    mock_subgraph = Subgraph(entities=[e_acme, e_globex], relations=[])

    with (
        patch("mnemosine.retrieval.pipeline.LLMClient") as mock_llm_cls,
        patch(
            "mnemosine.retrieval.pipeline.get_seed_entities",
            new_callable=AsyncMock,
            return_value=[e_acme, e_globex],
        ),
        patch("mnemosine.retrieval.pipeline.HybridStrategy") as mock_strat_cls,
        patch(
            "mnemosine.retrieval.pipeline.fetch_nodes_by_ids",
            new_callable=AsyncMock,
            return_value=[],
        ),
        patch("litellm.acompletion", new_callable=AsyncMock) as mock_completion,
    ):
        mock_strat = AsyncMock()
        mock_strat.retrieve = AsyncMock(return_value=mock_subgraph)
        mock_strat_cls.return_value = mock_strat

        mock_llm = AsyncMock()
        mock_llm.embed.return_value = [0.1] * 10
        mock_llm_cls.return_value = mock_llm

        mock_response = MagicMock()
        mock_response.choices[0].message.content = "risposta"
        mock_completion.return_value = mock_response

        from mnemosine.retrieval.pipeline import run_retrieval

        req = QueryRequest(
            query="chi è Mario?",
            strategy="hybrid",
            options=QueryOptions(filters={"tenant": "acme"}),
        )
        response = await run_retrieval(
            graph_id="test-uuid",
            request=req,
            llm_config_dict={
                "extraction": {
                    "provider": "openai",
                    "base_url": "http://x",
                    "model": "gpt-4o-mini",
                    "api_key": "k",
                },
                "embedding": {
                    "provider": "openai",
                    "base_url": "http://x",
                    "model": "text-embedding-3-small",
                    "api_key": "k",
                },
            },
        )

    # Only the "acme" entity should survive the filter
    assert response.sources == ["e1"]
