from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from mnemosine.ingestion.pipeline import ingest_task, run_ingestion

_ONTOLOGY_YAML = """
meta:
  name: t
  description: d
  version: "1.0.0"
  language: en
classes:
  Person:
    description: p
    properties:
      - {name: id, type: string, required: true}
      - {name: name, type: string, required: true}
relations: {}
"""


@pytest.mark.asyncio
async def test_run_ingestion_calls_merge_for_each_entity() -> None:
    from mnemosine.models.extraction import ExtractionEntity, ExtractionOutput

    mock_ontology = {"yaml_content": _ONTOLOGY_YAML}

    with (
        patch(
            "mnemosine.ingestion.pipeline.fetch_one",
            new_callable=AsyncMock,
            return_value=mock_ontology,
        ),
        patch(
            "mnemosine.ingestion.pipeline.vector_search",
            new_callable=AsyncMock,
            return_value=[],
        ),
        patch("mnemosine.ingestion.pipeline.LLMClient") as mock_llm_cls,
        patch("mnemosine.ingestion.pipeline.merge_entity", new_callable=AsyncMock) as mock_merge,
        patch("mnemosine.ingestion.pipeline.merge_edge", new_callable=AsyncMock),
        patch("mnemosine.ingestion.pipeline.upsert_embedding", new_callable=AsyncMock),
        patch("mnemosine.ingestion.pipeline.execute", new_callable=AsyncMock),
    ):
        mock_llm = AsyncMock()
        mock_llm.extract.return_value = ExtractionOutput(
            entities=[
                ExtractionEntity(
                    id="person_mario",
                    name="Mario",
                    class_="Person",
                    text_span="Mario",
                    description="Mario is a person.",
                    properties={},
                )
            ],
            relations=[],
        )
        mock_llm.embed.return_value = [0.1] * 1536
        mock_llm_cls.return_value = mock_llm

        result = await run_ingestion(
            graph_id="test-uuid",
            text="Mario è una persona.",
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

    mock_merge.assert_called()
    assert result["entities_created"] >= 1


_LLM_CONFIG_DICT: dict[str, object] = {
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
}


@pytest.mark.asyncio
async def test_run_ingestion_embeds_description_not_name() -> None:
    """Embedding text must be the entity description, not name+properties."""
    from mnemosine.models.extraction import ExtractionEntity, ExtractionOutput

    mock_ontology = {"yaml_content": _ONTOLOGY_YAML}

    with (
        patch(
            "mnemosine.ingestion.pipeline.fetch_one",
            new_callable=AsyncMock,
            return_value=mock_ontology,
        ),
        patch(
            "mnemosine.ingestion.pipeline.vector_search",
            new_callable=AsyncMock,
            return_value=[],
        ),
        patch("mnemosine.ingestion.pipeline.LLMClient") as mock_llm_cls,
        patch("mnemosine.ingestion.pipeline.merge_entity", new_callable=AsyncMock) as mock_merge,
        patch("mnemosine.ingestion.pipeline.merge_edge", new_callable=AsyncMock),
        patch(
            "mnemosine.ingestion.pipeline.upsert_embedding",
            new_callable=AsyncMock,
        ) as mock_upsert,
        patch("mnemosine.ingestion.pipeline.execute", new_callable=AsyncMock),
    ):
        mock_llm = AsyncMock()
        mock_llm.extract.return_value = ExtractionOutput(
            entities=[
                ExtractionEntity(
                    id="person_mario",
                    name="Mario",
                    class_="Person",
                    text_span="Mario",
                    description="Mario is an Italian plumber who lives in Rome.",
                    properties={"age": 30},
                )
            ],
            relations=[],
        )
        mock_llm.embed.return_value = [0.1] * 1536
        mock_llm_cls.return_value = mock_llm

        await run_ingestion(
            graph_id="test-uuid",
            text="Mario è una persona.",
            llm_config_dict=_LLM_CONFIG_DICT,
        )

    # embed() should be called with the description, not "{name} {prop_values}"
    embed_calls = [str(c) for c in mock_llm.embed.call_args_list]
    assert any("Mario is an Italian plumber" in c for c in embed_calls)

    # upsert_embedding should receive description parameter
    upsert_call = mock_upsert.call_args
    assert "Mario is an Italian plumber" in str(upsert_call)

    # merge_entity should store _description as a property
    merge_call = mock_merge.call_args
    props = merge_call.kwargs.get("properties") or merge_call[0][3]
    assert props.get("_description") == "Mario is an Italian plumber who lives in Rome."


def test_ingest_task_closes_pool_after_success() -> None:
    """Pool must be closed after task completes so the next asyncio.run() gets a fresh loop."""
    with (
        patch("mnemosine.ingestion.pipeline.execute", new_callable=AsyncMock),
        patch(
            "mnemosine.ingestion.pipeline.run_ingestion",
            new_callable=AsyncMock,
            return_value={"entities_created": 1, "relations_created": 0},
        ),
        patch("mnemosine.ingestion.pipeline.close_pool", new_callable=AsyncMock) as mock_close,
    ):
        ingest_task.run("graph-id", "text", _LLM_CONFIG_DICT, "job-id")

    mock_close.assert_awaited_once()


def test_ingest_task_closes_pool_after_failure() -> None:
    """Pool must be closed even when ingestion raises, to prevent event-loop mismatch."""
    with (
        patch("mnemosine.ingestion.pipeline.execute", new_callable=AsyncMock),
        patch(
            "mnemosine.ingestion.pipeline.run_ingestion",
            new_callable=AsyncMock,
            side_effect=ValueError("extraction failed"),
        ),
        patch("mnemosine.ingestion.pipeline.close_pool", new_callable=AsyncMock) as mock_close,
        pytest.raises(ValueError, match="extraction failed"),
    ):
        ingest_task.run("graph-id", "text", _LLM_CONFIG_DICT, "job-id")

    mock_close.assert_awaited_once()


@pytest.mark.asyncio
async def test_run_ingestion_merges_metadata_into_entity_props() -> None:
    """metadata dict must appear in props passed to merge_entity."""
    from mnemosine.models.extraction import ExtractionEntity, ExtractionOutput

    with (
        patch(
            "mnemosine.ingestion.pipeline.fetch_one",
            new_callable=AsyncMock,
            return_value={"yaml_content": _ONTOLOGY_YAML},
        ),
        patch(
            "mnemosine.ingestion.pipeline.vector_search",
            new_callable=AsyncMock,
            return_value=[],
        ),
        patch("mnemosine.ingestion.pipeline.LLMClient") as mock_llm_cls,
        patch("mnemosine.ingestion.pipeline.merge_entity", new_callable=AsyncMock) as mock_merge,
        patch("mnemosine.ingestion.pipeline.merge_edge", new_callable=AsyncMock),
        patch("mnemosine.ingestion.pipeline.upsert_embedding", new_callable=AsyncMock),
        patch("mnemosine.ingestion.pipeline.execute", new_callable=AsyncMock),
    ):
        mock_llm = AsyncMock()
        mock_llm.extract.return_value = ExtractionOutput(
            entities=[
                ExtractionEntity(
                    id="person_mario",
                    name="Mario",
                    class_="Person",
                    text_span="Mario",
                    description="desc",
                    properties={"age": 30},
                )
            ],
            relations=[],
        )
        mock_llm.embed.return_value = [0.1] * 1536
        mock_llm_cls.return_value = mock_llm

        await run_ingestion(
            graph_id="test-uuid",
            text="Mario è una persona.",
            llm_config_dict=_LLM_CONFIG_DICT,
            metadata={"tenant": ["acme"]},
        )

    call_args = mock_merge.call_args
    props = call_args.kwargs.get("properties") or call_args[0][3]
    assert props.get("tenant") == ["acme"]


@pytest.mark.asyncio
async def test_run_ingestion_metadata_wins_over_llm_props() -> None:
    """metadata key overrides extracted property of same name."""
    from mnemosine.models.extraction import ExtractionEntity, ExtractionOutput

    with (
        patch(
            "mnemosine.ingestion.pipeline.fetch_one",
            new_callable=AsyncMock,
            return_value={"yaml_content": _ONTOLOGY_YAML},
        ),
        patch(
            "mnemosine.ingestion.pipeline.vector_search",
            new_callable=AsyncMock,
            return_value=[],
        ),
        patch("mnemosine.ingestion.pipeline.LLMClient") as mock_llm_cls,
        patch("mnemosine.ingestion.pipeline.merge_entity", new_callable=AsyncMock) as mock_merge,
        patch("mnemosine.ingestion.pipeline.merge_edge", new_callable=AsyncMock),
        patch("mnemosine.ingestion.pipeline.upsert_embedding", new_callable=AsyncMock),
        patch("mnemosine.ingestion.pipeline.execute", new_callable=AsyncMock),
    ):
        mock_llm = AsyncMock()
        mock_llm.extract.return_value = ExtractionOutput(
            entities=[
                ExtractionEntity(
                    id="e1",
                    name="X",
                    class_="Person",
                    text_span="X",
                    description="desc",
                    properties={"source": ["llm-extracted"]},
                )
            ],
            relations=[],
        )
        mock_llm.embed.return_value = [0.1] * 1536
        mock_llm_cls.return_value = mock_llm

        await run_ingestion(
            graph_id="test-uuid",
            text="X è qualcosa.",
            llm_config_dict=_LLM_CONFIG_DICT,
            metadata={"source": ["metadata-wins"]},
        )

    call_args = mock_merge.call_args
    props = call_args.kwargs.get("properties") or call_args[0][3]
    assert props.get("source") == ["metadata-wins"]


@pytest.mark.asyncio
async def test_run_ingestion_passes_metadata_to_upsert_embedding() -> None:
    """metadata must be forwarded to upsert_embedding."""
    from mnemosine.models.extraction import ExtractionEntity, ExtractionOutput

    with (
        patch(
            "mnemosine.ingestion.pipeline.fetch_one",
            new_callable=AsyncMock,
            return_value={"yaml_content": _ONTOLOGY_YAML},
        ),
        patch(
            "mnemosine.ingestion.pipeline.vector_search",
            new_callable=AsyncMock,
            return_value=[],
        ),
        patch("mnemosine.ingestion.pipeline.LLMClient") as mock_llm_cls,
        patch("mnemosine.ingestion.pipeline.merge_entity", new_callable=AsyncMock),
        patch("mnemosine.ingestion.pipeline.merge_edge", new_callable=AsyncMock),
        patch(
            "mnemosine.ingestion.pipeline.upsert_embedding",
            new_callable=AsyncMock,
        ) as mock_upsert,
        patch("mnemosine.ingestion.pipeline.execute", new_callable=AsyncMock),
    ):
        mock_llm = AsyncMock()
        mock_llm.extract.return_value = ExtractionOutput(
            entities=[
                ExtractionEntity(
                    id="e1",
                    name="X",
                    class_="Person",
                    text_span="X",
                    description="desc",
                    properties={},
                )
            ],
            relations=[],
        )
        mock_llm.embed.return_value = [0.1] * 1536
        mock_llm_cls.return_value = mock_llm

        await run_ingestion(
            graph_id="test-uuid",
            text="X.",
            llm_config_dict=_LLM_CONFIG_DICT,
            metadata={"tenant": ["acme"]},
        )

    call_kwargs = mock_upsert.call_args.kwargs
    assert call_kwargs.get("metadata") == {"tenant": ["acme"]}


def test_ingest_task_backward_compatible_no_metadata_arg() -> None:
    """ingest_task.run() without metadata arg must not raise (backward compat)."""
    with (
        patch("mnemosine.ingestion.pipeline.execute", new_callable=AsyncMock),
        patch(
            "mnemosine.ingestion.pipeline.run_ingestion",
            new_callable=AsyncMock,
            return_value={"entities_created": 0, "relations_created": 0},
        ),
        patch("mnemosine.ingestion.pipeline.close_pool", new_callable=AsyncMock),
    ):
        # 4 args (no metadata) — must not raise
        ingest_task.run("graph-id", "text", _LLM_CONFIG_DICT, "job-id")
