from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from mnemosine.llm.client import LLMClient
from mnemosine.models.graph import LLMConfig, LLMProviderConfig


def _make_config() -> LLMConfig:
    cfg = LLMProviderConfig(
        provider="openai",
        base_url="https://api.openai.com/v1",
        model="gpt-4o-mini",
        api_key="test-key",
    )
    return LLMConfig(extraction=cfg, embedding=cfg)


@pytest.mark.asyncio
async def test_extract_returns_parsed_output() -> None:
    mock_response = MagicMock()
    mock_response.choices[0].message.content = '{"entities": [], "relations": []}'

    with patch("litellm.acompletion", new_callable=AsyncMock, return_value=mock_response):
        client = LLMClient(_make_config())
        result = await client.extract(
            text="testo di test",
            ontology_yaml="meta:\n  name: test",
            existing_entities=[],
        )
    assert result.entities == []
    assert result.relations == []


@pytest.mark.asyncio
async def test_embed_returns_float_list() -> None:
    mock_response = MagicMock()
    mock_response.data[0].embedding = [0.1, 0.2, 0.3]

    with patch("litellm.aembedding", new_callable=AsyncMock, return_value=mock_response):
        client = LLMClient(_make_config())
        result = await client.embed("Mario Rossi")
    assert result == [0.1, 0.2, 0.3]


@pytest.mark.asyncio
async def test_extract_prompt_requests_description() -> None:
    mock_response = MagicMock()
    mock_response.choices[0].message.content = json.dumps(
        {
            "entities": [
                {
                    "id": "person_mario",
                    "name": "Mario",
                    "class": "Person",
                    "text_span": "Mario è un idraulico.",
                    "description": "Mario is an Italian plumber mentioned in the text.",
                    "properties": {},
                }
            ],
            "relations": [],
        }
    )

    with patch(
        "litellm.acompletion",
        new_callable=AsyncMock,
        return_value=mock_response,
    ) as mock_call:
        client = LLMClient(_make_config())
        result = await client.extract(
            text="Mario è un idraulico.",
            ontology_yaml="meta:\n  name: test",
            existing_entities=[],
        )

    assert result.entities[0].description == "Mario is an Italian plumber mentioned in the text."
    # Verify prompt mentions description
    system_msg = mock_call.call_args.kwargs["messages"][0]["content"]
    assert "description" in system_msg
