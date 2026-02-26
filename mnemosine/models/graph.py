from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel


class LLMProviderConfig(BaseModel):
    provider: str
    base_url: str
    model: str
    api_key: str


class LLMConfig(BaseModel):
    extraction: LLMProviderConfig
    embedding: LLMProviderConfig


class Graph(BaseModel):
    id: uuid.UUID
    name: str
    llm_config: LLMConfig
    created_at: datetime


class ApiKey(BaseModel):
    key: str
    name: str
    created_at: datetime


class RoleBinding(BaseModel):
    id: uuid.UUID
    api_key: str
    graph_id: uuid.UUID
    role: str  # 'reader' | 'writer' | 'admin'
    created_at: datetime
