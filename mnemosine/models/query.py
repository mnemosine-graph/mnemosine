from __future__ import annotations

from typing import Any, Literal, TypedDict

from pydantic import BaseModel, Field


class QueryOptions(BaseModel):
    max_hops: int = 2
    top_k: int = 10
    context_budget: int = 4000
    filters: dict[str, str | list[str]] = Field(default_factory=dict)


class QueryRequest(BaseModel):
    query: str
    strategy: Literal["khop", "hybrid", "pcst"] = "hybrid"
    options: QueryOptions = Field(default_factory=QueryOptions)
    generate: bool = True
    output_format: str = "json"


class QueryResponse(BaseModel):
    answer: str | None = None
    subgraph: str | dict | None = None
    sources: list[str] = []


class CypherQueryRequest(BaseModel):
    cypher: str
    output_format: str = "json"


class CypherQueryResponse(BaseModel):
    rows: list[dict[str, Any]]
    columns: list[str]
    count: int
    formatted: str | None = None


class _CypherQueryResultRequired(TypedDict):
    rows: list[dict[str, Any]]
    columns: list[str]
    count: int


class CypherQueryResult(_CypherQueryResultRequired, total=False):
    formatted: str | None
