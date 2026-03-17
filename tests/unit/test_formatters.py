from __future__ import annotations

import pytest

from mnemosine.retrieval.formatters.base import Subgraph, SubgraphEntity, SubgraphRelation
from mnemosine.retrieval.formatters.registry import formatter_registry


def _make_subgraph() -> Subgraph:
    return Subgraph(
        entities=[
            SubgraphEntity(id="person_mario", name="Mario", class_="Person", properties={}),
            SubgraphEntity(id="person_luigi", name="Luigi", class_="Person", properties={}),
        ],
        relations=[
            SubgraphRelation(relation="knows", from_id="person_mario", to_id="person_luigi")
        ],
    )


def test_json_formatter_returns_dict() -> None:
    result = formatter_registry.format("json", _make_subgraph())
    assert isinstance(result, dict)
    assert "entities" in result
    assert "relations" in result


def test_dot_formatter_contains_digraph_and_labels() -> None:
    result = formatter_registry.format("dot", _make_subgraph())
    assert isinstance(result, str)
    assert "digraph" in result
    assert "Mario" in result
    assert "knows" in result


def test_text_formatter_shows_triples() -> None:
    result = formatter_registry.format("text", _make_subgraph())
    assert isinstance(result, str)
    assert "Mario" in result
    assert "knows" in result
    assert "Luigi" in result


def test_text_formatter_includes_description() -> None:
    subgraph = Subgraph(
        entities=[
            SubgraphEntity(
                id="e1",
                name="Mario",
                class_="Person",
                properties={"_description": "Italian plumber."},
            ),
            SubgraphEntity(id="e2", name="Luigi", class_="Person", properties={}),
        ],
        relations=[],
    )
    result = formatter_registry.format("text", subgraph)
    assert "Description: Italian plumber." in result
    assert result.count("Description:") == 1  # Luigi has no description — no line emitted


def test_markdown_formatter_has_table_syntax() -> None:
    result = formatter_registry.format("markdown", _make_subgraph())
    assert isinstance(result, str)
    assert "|" in result


def test_markdown_formatter_includes_description() -> None:
    subgraph = Subgraph(
        entities=[
            SubgraphEntity(
                id="e1",
                name="Mario",
                class_="Person",
                properties={"_description": "Italian plumber."},
            ),
            SubgraphEntity(id="e2", name="Luigi", class_="Person", properties={}),
        ],
        relations=[],
    )
    result = formatter_registry.format("markdown", subgraph)
    assert "Description" in result
    assert "Italian plumber." in result


def test_dot_formatter_includes_description_in_label() -> None:
    subgraph = Subgraph(
        entities=[
            SubgraphEntity(
                id="e1",
                name="Mario",
                class_="Person",
                properties={"_description": "Italian plumber."},
            ),
            SubgraphEntity(id="e2", name="Luigi", class_="Person", properties={}),
        ],
        relations=[],
    )
    result = formatter_registry.format("dot", subgraph)
    assert 'label="Mario (Person)\\nItalian plumber."' in result
    # Luigi has no description — label must not have a trailing \n
    assert 'label="Luigi (Person)"' in result


def test_unknown_format_raises_value_error() -> None:
    with pytest.raises(ValueError, match="unknown_fmt"):
        formatter_registry.format("unknown_fmt", _make_subgraph())


def test_list_formats_includes_builtins() -> None:
    formats = formatter_registry.list_formats()
    assert {"json", "dot", "text", "markdown"}.issubset(set(formats))
