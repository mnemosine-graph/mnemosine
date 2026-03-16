from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import pytest

from mnemosine.db.vector import _merge_metadata, build_search_query

# ---------------------------------------------------------------------------
# _merge_metadata
# ---------------------------------------------------------------------------


def test_merge_metadata_unions_arrays() -> None:
    old = {"tenant": ["acme"]}
    new = {"tenant": ["globex"]}
    result = _merge_metadata(old, new)
    assert result == {"tenant": ["acme", "globex"]}


def test_merge_metadata_deduplicates() -> None:
    old = {"tenant": ["acme", "globex"]}
    new = {"tenant": ["acme"]}
    result = _merge_metadata(old, new)
    assert result == {"tenant": ["acme", "globex"]}


def test_merge_metadata_adds_new_keys() -> None:
    old = {"tenant": ["acme"]}
    new = {"source": ["doc-1"]}
    result = _merge_metadata(old, new)
    assert result == {"tenant": ["acme"], "source": ["doc-1"]}


def test_merge_metadata_empty_old() -> None:
    result = _merge_metadata({}, {"tenant": ["acme"]})
    assert result == {"tenant": ["acme"]}


def test_merge_metadata_empty_new() -> None:
    result = _merge_metadata({"tenant": ["acme"]}, {})
    assert result == {"tenant": ["acme"]}


def test_merge_metadata_both_empty() -> None:
    assert _merge_metadata({}, {}) == {}


# ---------------------------------------------------------------------------
# build_search_query — existing tests
# ---------------------------------------------------------------------------


def test_build_search_query_returns_sql_and_params() -> None:
    sql, params = build_search_query(
        graph_id="uuid-123",
        embedding=[0.1, 0.2, 0.3],
        top_k=5,
    )
    assert "node_embeddings" in sql
    assert "uuid-123" in params
    assert 5 in params


def test_build_search_query_selects_entity_class() -> None:
    sql, _ = build_search_query(
        graph_id="uuid-123",
        embedding=[0.1, 0.2, 0.3],
        top_k=5,
    )
    assert "entity_class" in sql


def test_build_search_query_selects_description() -> None:
    sql, _ = build_search_query(
        graph_id="uuid-123",
        embedding=[0.1, 0.2, 0.3],
        top_k=5,
    )
    assert "description" in sql


# ---------------------------------------------------------------------------
# build_search_query — filter tests
# ---------------------------------------------------------------------------


def test_build_search_query_no_filter_unchanged() -> None:
    """Without filters, query must not contain metadata conditions."""
    sql, params = build_search_query("uuid-1", [0.1], 5)
    assert "metadata" not in sql
    assert len(params) == 3  # vec_str, graph_id, top_k


def test_build_search_query_single_value_filter() -> None:
    """Single filter key+value adds one AND clause with bound params."""
    sql, params = build_search_query(
        "uuid-1",
        [0.1],
        5,
        filters={"tenant": ["acme"]},
    )
    assert "metadata" in sql
    assert "tenant" in params  # key is a bound parameter
    assert '["acme"]' in params  # value is a bound parameter
    assert "$4" in sql
    assert "$5" in sql
    # No string interpolation of key or value
    assert "acme" not in sql


def test_build_search_query_multi_value_or_filter() -> None:
    """Multiple values for same key produce OR clauses."""
    sql, params = build_search_query(
        "uuid-1",
        [0.1],
        5,
        filters={"tenant": ["acme", "globex"]},
    )
    assert sql.count("@>") == 2
    assert " OR " in sql
    assert '["acme"]' in params
    assert '["globex"]' in params


def test_build_search_query_multi_key_and_filter() -> None:
    """Multiple filter keys produce AND clauses."""
    sql, params = build_search_query(
        "uuid-1",
        [0.1],
        5,
        filters={"tenant": ["acme"], "source": ["doc-1"]},
    )
    assert sql.count("AND") >= 2  # graph_id AND + at least one filter AND
    assert "tenant" in params
    assert "source" in params


def test_build_search_query_invalid_key_raises() -> None:
    """Filter keys with non-alphanumeric chars must raise ValueError."""
    with pytest.raises(ValueError, match="Invalid filter key"):
        build_search_query("uuid-1", [0.1], 5, filters={"bad-key!": ["v"]})


def test_build_search_query_jsonb_cast_in_sql() -> None:
    """Values must be cast to jsonb in SQL."""
    sql, _ = build_search_query("uuid-1", [0.1], 5, filters={"tenant": ["acme"]})
    assert "::jsonb" in sql
    assert "::text" not in sql


def test_build_search_query_empty_values_list_skipped() -> None:
    """A filter key with empty values list must be ignored (no SQL clause)."""
    sql, params = build_search_query("uuid-1", [0.1], 5, filters={"tenant": []})
    assert "metadata" not in sql
    assert len(params) == 3  # same as no filter


# ---------------------------------------------------------------------------
# upsert_embedding
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_upsert_embedding_merges_metadata_with_existing() -> None:
    """upsert_embedding must fetch existing metadata and array-union merge it."""
    existing_row = {"metadata": {"tenant": ["acme"]}}
    with (
        patch("mnemosine.db.vector.fetch_one", new_callable=AsyncMock, return_value=existing_row),
        patch("mnemosine.db.vector.execute", new_callable=AsyncMock) as mock_exec,
    ):
        from mnemosine.db.vector import upsert_embedding

        await upsert_embedding(
            graph_id="g1",
            entity_id="e1",
            entity_name="Mario",
            entity_class="Person",
            description="desc",
            embedding=[0.1, 0.2],
            metadata={"tenant": ["globex"]},
        )

    args = mock_exec.call_args[0]
    merged = json.loads(args[-1])  # last param is merged_meta JSON string
    assert merged == {"tenant": ["acme", "globex"]}


@pytest.mark.asyncio
async def test_upsert_embedding_empty_metadata_on_new_entity() -> None:
    """When no existing row and no metadata, metadata is stored as {}."""
    with (
        patch("mnemosine.db.vector.fetch_one", new_callable=AsyncMock, return_value=None),
        patch("mnemosine.db.vector.execute", new_callable=AsyncMock) as mock_exec,
    ):
        from mnemosine.db.vector import upsert_embedding

        await upsert_embedding(
            graph_id="g1",
            entity_id="e1",
            entity_name="Mario",
            entity_class="Person",
            description="desc",
            embedding=[0.1],
        )

    args = mock_exec.call_args[0]
    merged = json.loads(args[-1])
    assert merged == {}


@pytest.mark.asyncio
async def test_upsert_embedding_backward_compatible_no_metadata_param() -> None:
    """upsert_embedding works without metadata param (default None)."""
    with (
        patch("mnemosine.db.vector.fetch_one", new_callable=AsyncMock, return_value=None),
        patch("mnemosine.db.vector.execute", new_callable=AsyncMock),
    ):
        from mnemosine.db.vector import upsert_embedding

        # Must not raise
        await upsert_embedding("g1", "e1", "Mario", "Person", "desc", [0.1])
