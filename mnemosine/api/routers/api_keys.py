from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from mnemosine.api.deps import get_current_user_optional
from mnemosine.db.postgres import execute, fetch_all, fetch_one
from mnemosine.models.user import User

router = APIRouter(prefix="/api-keys", tags=["api-keys"])


class CreateApiKeyRequest(BaseModel):
    name: str


async def _get_user_limits(user_id: str) -> dict:
    """Fetch user limits row.

    Args:
        user_id: UUID string of the user.

    Returns:
        Dict with limit fields.

    Raises:
        HTTPException: 404 if user limits not found.
    """
    row = await fetch_one(
        "SELECT max_graphs, max_api_keys, max_ingestion_jobs_per_month "
        "FROM mnemosine_mgmt.user_limits WHERE user_id = $1",
        user_id,
    )
    if row is None:
        raise HTTPException(status_code=404, detail="User limits not found")
    return dict(row)


@router.get("")
async def list_api_keys(
    x_master_key: str | None = Header(default=None),
    current_user: User | None = Depends(get_current_user_optional),  # noqa: B008
) -> list[dict]:
    """List API keys. Master key → all keys. JWT → owned keys only.

    Args:
        x_master_key: Optional master key header.
        current_user: Optional JWT-authenticated user.

    Returns:
        List of API key dicts.

    Raises:
        HTTPException: 401 if no valid authentication provided.
    """
    from mnemosine.config import settings

    if x_master_key is not None:
        if x_master_key != settings.master_key:
            raise HTTPException(status_code=401, detail="Invalid master key")
        rows = await fetch_all(
            "SELECT key, name, created_at FROM mnemosine_mgmt.api_keys ORDER BY created_at DESC"
        )
        return [dict(r) for r in rows]

    if current_user is not None:
        rows = await fetch_all(
            "SELECT key, name, created_at FROM mnemosine_mgmt.api_keys"
            " WHERE owner_id = $1 ORDER BY created_at DESC",
            str(current_user.id),
        )
        return [dict(r) for r in rows]

    raise HTTPException(status_code=401, detail="Provide X-Master-Key or Bearer token")


@router.post("", status_code=201)
async def create_api_key(
    body: CreateApiKeyRequest,
    x_master_key: str | None = Header(default=None),
    current_user: User | None = Depends(get_current_user_optional),  # noqa: B008
) -> dict:
    """Create a new API key.

    Args:
        body: Key name.
        x_master_key: Optional master key.
        current_user: Optional JWT-authenticated user.

    Returns:
        Dict with key and name.

    Raises:
        HTTPException: 401 if no valid auth.
        HTTPException: 429 if user's max_api_keys limit is reached.
    """
    from mnemosine.config import settings

    owner_id: str | None = None

    if x_master_key is not None:
        if x_master_key != settings.master_key:
            raise HTTPException(status_code=401, detail="Invalid master key")
    elif current_user is not None:
        user_id = str(current_user.id)
        owner_id = user_id
        limits = await _get_user_limits(user_id)
        current_keys = await fetch_all(
            "SELECT key FROM mnemosine_mgmt.api_keys WHERE owner_id = $1", user_id
        )
        if len(current_keys) >= limits["max_api_keys"]:
            raise HTTPException(
                status_code=429,
                detail={
                    "error": "limit_exceeded",
                    "limit": "max_api_keys",
                    "max": limits["max_api_keys"],
                },
            )
    else:
        raise HTTPException(status_code=401, detail="Provide X-Master-Key or Bearer token")

    key = secrets.token_urlsafe(32)
    await execute(
        "INSERT INTO mnemosine_mgmt.api_keys (key, name, owner_id) VALUES ($1, $2, $3)",
        key,
        body.name,
        owner_id,
    )
    return {"key": key, "name": body.name}


@router.delete("/{key}", status_code=204)
async def revoke_api_key(
    key: str,
    x_master_key: str | None = Header(default=None),
    current_user: User | None = Depends(get_current_user_optional),  # noqa: B008
) -> None:
    """Revoke an API key. Master key revokes any key. JWT revokes only owned keys.

    Args:
        key: The API key string to revoke.
        x_master_key: Optional master key.
        current_user: Optional JWT-authenticated user.

    Raises:
        HTTPException: 401 if no valid auth.
        HTTPException: 403 if JWT user doesn't own the key.
        HTTPException: 404 if key not found (JWT auth).
    """
    from mnemosine.config import settings

    if x_master_key is not None:
        if x_master_key != settings.master_key:
            raise HTTPException(status_code=401, detail="Invalid master key")
        await execute("DELETE FROM mnemosine_mgmt.api_keys WHERE key=$1", key)
        return

    if current_user is not None:
        row = await fetch_one(
            "SELECT owner_id FROM mnemosine_mgmt.api_keys WHERE key = $1", key
        )
        if row is None:
            raise HTTPException(status_code=404, detail="API key not found")
        if str(row["owner_id"]) != str(current_user.id):
            raise HTTPException(status_code=403, detail="You do not own this API key")
        await execute("DELETE FROM mnemosine_mgmt.api_keys WHERE key=$1", key)
        return

    raise HTTPException(status_code=401, detail="Provide X-Master-Key or Bearer token")
