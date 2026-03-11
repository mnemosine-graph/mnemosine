from __future__ import annotations

from pydantic import BaseModel, Field


class ExtractionEntity(BaseModel):
    id: str
    name: str
    class_: str = Field(alias="class")
    text_span: str
    description: str
    properties: dict[str, object]

    model_config = {"populate_by_name": True}


class ExtractionRelation(BaseModel):
    relation: str
    from_id: str
    to_id: str
    text_span: str | None = None


class ExtractionOutput(BaseModel):
    entities: list[ExtractionEntity]
    relations: list[ExtractionRelation]
