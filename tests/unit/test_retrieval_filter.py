from __future__ import annotations

from mnemosine.retrieval.formatters.base import Subgraph, SubgraphEntity, SubgraphRelation


def _make_entity(id_: str, props: dict) -> SubgraphEntity:
    return SubgraphEntity(id=id_, name=id_, class_="T", properties=props)


def _make_relation(from_id: str, to_id: str) -> SubgraphRelation:
    return SubgraphRelation(relation="rel", from_id=from_id, to_id=to_id)


# --- _normalize_filters ---


def test_normalize_filters_scalar_to_list() -> None:
    from mnemosine.retrieval.pipeline import _normalize_filters

    result = _normalize_filters({"tenant": "acme"})
    assert result == {"tenant": ["acme"]}


def test_normalize_filters_list_unchanged() -> None:
    from mnemosine.retrieval.pipeline import _normalize_filters

    result = _normalize_filters({"tenant": ["acme", "globex"]})
    assert result == {"tenant": ["acme", "globex"]}


def test_normalize_filters_empty_unchanged() -> None:
    from mnemosine.retrieval.pipeline import _normalize_filters

    assert _normalize_filters({}) == {}


# --- _apply_filters ---


def test_apply_filters_noop_when_empty() -> None:
    from mnemosine.retrieval.pipeline import _apply_filters

    e1 = _make_entity("e1", {"tenant": ["acme"]})
    subgraph = Subgraph(entities=[e1], relations=[])
    _apply_filters(subgraph, {})
    assert len(subgraph.entities) == 1


def test_apply_filters_keeps_matching_entity() -> None:
    from mnemosine.retrieval.pipeline import _apply_filters

    e1 = _make_entity("e1", {"tenant": ["acme"]})
    subgraph = Subgraph(entities=[e1], relations=[])
    _apply_filters(subgraph, {"tenant": ["acme"]})
    assert len(subgraph.entities) == 1


def test_apply_filters_removes_non_matching_entity() -> None:
    from mnemosine.retrieval.pipeline import _apply_filters

    e1 = _make_entity("e1", {"tenant": ["globex"]})
    subgraph = Subgraph(entities=[e1], relations=[])
    _apply_filters(subgraph, {"tenant": ["acme"]})
    assert len(subgraph.entities) == 0


def test_apply_filters_or_semantics_for_values() -> None:
    from mnemosine.retrieval.pipeline import _apply_filters

    e1 = _make_entity("e1", {"tenant": ["globex"]})
    subgraph = Subgraph(entities=[e1], relations=[])
    _apply_filters(subgraph, {"tenant": ["acme", "globex"]})
    assert len(subgraph.entities) == 1


def test_apply_filters_and_semantics_for_keys() -> None:
    from mnemosine.retrieval.pipeline import _apply_filters

    # e1 has tenant but not source
    e1 = _make_entity("e1", {"tenant": ["acme"]})
    # e2 has both
    e2 = _make_entity("e2", {"tenant": ["acme"], "source": ["doc-1"]})
    subgraph = Subgraph(entities=[e1, e2], relations=[])
    _apply_filters(subgraph, {"tenant": ["acme"], "source": ["doc-1"]})
    assert [e.id for e in subgraph.entities] == ["e2"]


def test_apply_filters_absent_key_excludes_entity() -> None:
    from mnemosine.retrieval.pipeline import _apply_filters

    e1 = _make_entity("e1", {})  # no tenant property
    subgraph = Subgraph(entities=[e1], relations=[])
    _apply_filters(subgraph, {"tenant": ["acme"]})
    assert len(subgraph.entities) == 0


def test_apply_filters_removes_dangling_relations() -> None:
    from mnemosine.retrieval.pipeline import _apply_filters

    e1 = _make_entity("e1", {"tenant": ["acme"]})
    e2 = _make_entity("e2", {"tenant": ["globex"]})
    r1 = _make_relation("e1", "e2")  # e2 will be removed
    r2 = _make_relation("e1", "e1")  # self-loop on e1, must be kept
    subgraph = Subgraph(entities=[e1, e2], relations=[r1, r2])
    _apply_filters(subgraph, {"tenant": ["acme"]})
    assert [e.id for e in subgraph.entities] == ["e1"]
    # r1 references e2 (removed) — must be dropped
    assert r1 not in subgraph.relations
    # r2 is self-loop on e1 — must be kept
    assert r2 in subgraph.relations


def test_apply_filters_multi_tenant_entity_included() -> None:
    from mnemosine.retrieval.pipeline import _apply_filters

    e1 = _make_entity("e1", {"tenant": ["acme", "globex"]})
    subgraph = Subgraph(entities=[e1], relations=[])
    _apply_filters(subgraph, {"tenant": ["acme"]})
    assert len(subgraph.entities) == 1
