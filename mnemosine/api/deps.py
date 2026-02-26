from __future__ import annotations

from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import Header, HTTPException, Request

from mnemosine.config import settings
from mnemosine.db.postgres import fetch_all

# Fixed role → permissions mapping. Roles are enforced in code; no DB table for roles.
ROLE_PERMISSIONS: dict[str, set[str]] = {
    "reader": {"read"},
    "writer": {"read", "write"},
    "admin":  {"read", "write", "admin"},
}


async def validate_master_key(x_master_key: str = Header()) -> None:
    """Validate the X-Master-Key header against the configured MASTER_KEY.

    Args:
        x_master_key: Value of the X-Master-Key request header.

    Raises:
        HTTPException: 401 if the key does not match MASTER_KEY.
    """
    if x_master_key != settings.master_key:
        raise HTTPException(status_code=401, detail="Invalid master key")


async def check_permission(api_key: str, graph_id: str, permission: str) -> None:
    """Verify that an API key has the given permission on a graph via role bindings.

    Args:
        api_key: The API key to check.
        graph_id: The graph UUID to check access for.
        permission: Required permission ('read', 'write', or 'admin').

    Raises:
        HTTPException: 403 if no binding exists or the role lacks the permission.
    """
    rows = await fetch_all(
        "SELECT role FROM mnemosine_mgmt.role_bindings WHERE api_key = $1 AND graph_id = $2",
        api_key,
        graph_id,
    )
    if not rows:
        raise HTTPException(status_code=403, detail="Access denied")
    all_perms = {p for row in rows for p in ROLE_PERMISSIONS.get(str(row["role"]), set())}
    if permission not in all_perms:
        raise HTTPException(status_code=403, detail="Insufficient permissions")


def require_permission(permission: str) -> Callable[..., Coroutine[Any, Any, None]]:
    """Return a FastAPI dependency that checks the API key against graph_id from the URL path.

    Args:
        permission: Required permission ('read', 'write', or 'admin').

    Returns:
        An async FastAPI dependency function.
    """
    async def _dep(request: Request, x_api_key: str = Header()) -> None:
        graph_id = request.path_params.get("graph_id", "")
        await check_permission(x_api_key, graph_id, permission)

    return _dep


# Temporary stub — will be removed once all routers are migrated to require_permission
async def validate_api_key(x_api_key: str = Header()) -> str:
    """Deprecated. Use require_permission() instead."""
    raise NotImplementedError("Use require_permission() or check_permission() instead")
