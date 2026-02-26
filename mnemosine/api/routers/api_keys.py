from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from mnemosine.api.deps import validate_master_key
from mnemosine.db.postgres import execute, fetch_all

router = APIRouter(prefix="/api-keys", tags=["api-keys"])


class CreateApiKeyRequest(BaseModel):
    name: str


@router.get("", dependencies=[Depends(validate_master_key)])
async def list_api_keys() -> list[dict[str, object]]:
    """List all API keys."""
    rows = await fetch_all(
        "SELECT key, name, created_at FROM mnemosine_mgmt.api_keys ORDER BY created_at DESC"
    )
    return [dict(r) for r in rows]


@router.post("", status_code=201, dependencies=[Depends(validate_master_key)])
async def create_api_key(body: CreateApiKeyRequest) -> dict[str, str]:
    """Create a new API key."""
    key = secrets.token_urlsafe(32)
    await execute(
        "INSERT INTO mnemosine_mgmt.api_keys (key, name) VALUES ($1, $2)",
        key,
        body.name,
    )
    return {"key": key, "name": body.name}


@router.delete("/{key}", status_code=204, dependencies=[Depends(validate_master_key)])
async def revoke_api_key(key: str) -> None:
    """Revoke an API key."""
    await execute("DELETE FROM mnemosine_mgmt.api_keys WHERE key=$1", key)
