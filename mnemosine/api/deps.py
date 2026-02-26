from __future__ import annotations

from fastapi import Header, HTTPException

from mnemosine.db.postgres import fetch_one


async def validate_api_key(x_api_key: str = Header()) -> str:
    """FastAPI dependency that validates the X-API-Key header.

    Args:
        x_api_key: Value of the X-API-Key request header.

    Returns:
        The graph_id (UUID string) associated with the API key.

    Raises:
        HTTPException: 401 if the key is not found.
    """
    row = await fetch_one(
        "SELECT graph_id FROM mnemosine_mgmt.api_keys WHERE key = $1",
        x_api_key,
    )
    if row is None:
        raise HTTPException(status_code=401, detail="Invalid API key")
    return str(row["graph_id"])
