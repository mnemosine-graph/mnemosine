from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class QueryOptions(BaseModel):
    max_hops: int = 2
    top_k: int = 10
    context_budget: int = 4000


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
