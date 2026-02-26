from __future__ import annotations

import yaml
from pydantic import BaseModel, model_validator


class OntologyMeta(BaseModel):
    name: str
    description: str
    version: str
    language: str


class OntologyProperty(BaseModel):
    name: str
    type: str
    required: bool = False
    description: str | None = None
    example: str | None = None


class OntologyClass(BaseModel):
    description: str
    examples: list[str] = []
    properties: list[OntologyProperty]

    @model_validator(mode="after")
    def check_reserved_properties(self) -> OntologyClass:
        names = [p.name for p in self.properties]
        if "id" not in names:
            raise ValueError("Every class must declare an 'id' property")
        if "name" not in names:
            raise ValueError("Every class must declare a 'name' property")
        return self


class OntologyRelation(BaseModel):
    description: str
    domain: list[str]
    range: list[str]
    examples: list[str] = []


class Ontology(BaseModel):
    meta: OntologyMeta
    classes: dict[str, OntologyClass]
    relations: dict[str, OntologyRelation]

    @classmethod
    def from_yaml(cls, yaml_str: str) -> Ontology:
        """Parse an Ontology from a YAML string.

        Args:
            yaml_str: A YAML-formatted string representing the full ontology
                definition, including meta, classes, and relations sections.

        Returns:
            A validated Ontology instance.

        Raises:
            ValueError: If any class is missing a required 'id' or 'name' property,
                or if the YAML structure does not match the expected schema.
        """
        data = yaml.safe_load(yaml_str)
        return cls.model_validate(data)

    def to_yaml(self) -> str:
        """Serialize this Ontology to a YAML string.

        Returns:
            A YAML-formatted string representation of the ontology.
        """
        return yaml.dump(self.model_dump(), allow_unicode=True)
