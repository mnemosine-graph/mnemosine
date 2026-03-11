from __future__ import annotations

from mnemosine.ingestion.resolver import merge_properties, resolve_entities
from mnemosine.models.extraction import ExtractionEntity


def _entity(
    id: str,
    name: str,
    class_: str = "Person",
    props: dict[str, object] | None = None,
    description: str = "",
) -> ExtractionEntity:
    return ExtractionEntity(
        id=id,
        name=name,
        class_=class_,
        text_span=name,
        description=description,
        properties=props or {},
    )


def test_exact_id_match_merges_properties() -> None:
    existing = [_entity("person_mario", "Mario", props={"age": 30})]
    new_ent = _entity("person_mario", "Mario Rossi", props={"city": "Roma"})
    resolved = resolve_entities([new_ent], existing)
    mario = next(e for e in resolved if e.id == "person_mario")
    assert mario.properties.get("age") == 30
    assert mario.properties.get("city") == "Roma"


def test_no_match_creates_new_entity() -> None:
    existing = [_entity("person_mario", "Mario")]
    new_ent = _entity("person_luigi", "Luigi")
    resolved = resolve_entities([new_ent], existing)
    assert any(e.id == "person_luigi" for e in resolved)


def test_merge_properties_preserves_existing_non_null() -> None:
    base = {"age": 30, "city": None}
    new = {"age": None, "city": "Roma", "job": "Dev"}
    merged = merge_properties(base, new)
    assert merged["age"] == 30
    assert merged["city"] == "Roma"
    assert merged["job"] == "Dev"


def test_exact_id_match_uses_new_description() -> None:
    existing = [_entity("person_mario", "Mario", description="Old description.")]
    new_ent = _entity("person_mario", "Mario Rossi", description="Updated description of Mario.")
    resolved = resolve_entities([new_ent], existing)
    mario = next(e for e in resolved if e.id == "person_mario")
    assert mario.description == "Updated description of Mario."
