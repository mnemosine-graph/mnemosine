from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from mnemosine.models.query import QueryRequest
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
