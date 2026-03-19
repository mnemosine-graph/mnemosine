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
    "admin": {"read", "write", "admin"},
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

    If a valid X-Master-Key is provided, the role binding check is bypassed entirely.

    Args:
        permission: Required permission ('read', 'write', or 'admin').

    Returns:
        An async FastAPI dependency function.
    """

    async def _dep(
        request: Request,
        x_master_key: str | None = Header(default=None),
        x_api_key: str | None = Header(default=None),
    ) -> None:
        if x_master_key is not None:
            if x_master_key != settings.master_key:
                raise HTTPException(status_code=401, detail="Invalid master key")
            return
        if x_api_key is None:
            raise HTTPException(status_code=401, detail="Provide X-Master-Key or X-Api-Key")
        graph_id = request.path_params.get("graph_id")
        if not graph_id:
            raise HTTPException(status_code=500, detail="graph_id path parameter missing")
        await check_permission(x_api_key, graph_id, permission)

    return _dep


# Ordered from highest to lowest priority for role resolution.
_ROLE_PRIORITY = ["admin", "writer", "reader"]


async def resolve_role(
    request: Request,
    x_master_key: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None),
) -> str:
    """Resolve the effective role of the caller for the target graph.

    Args:
        request: The incoming FastAPI request (used to extract graph_id).
        x_master_key: Optional master key header.
        x_api_key: Optional API key header.

    Returns:
        Role string: 'master', 'admin', 'writer', or 'reader'.
    """
    if x_master_key is not None and x_master_key == settings.master_key:
        return "master"

    if x_api_key is None:
        raise HTTPException(status_code=401, detail="Provide X-Master-Key or X-Api-Key")

    graph_id = request.path_params.get("graph_id")
    if not graph_id:
        raise HTTPException(status_code=500, detail="graph_id path parameter missing")

    # NOTE: require_permission also queries role_bindings via check_permission.
    # This duplication is known and can be consolidated in a future refactor.
    query = "SELECT role FROM mnemosine_mgmt.role_bindings WHERE api_key = $1 AND graph_id = $2"
    rows = await fetch_all(query, x_api_key, graph_id)
    if not rows:
        raise HTTPException(status_code=403, detail="Access denied")
    roles = {str(row["role"]) for row in rows}
    for role in _ROLE_PRIORITY:
        if role in roles:
            return role

    raise HTTPException(status_code=403, detail="Access denied")


from mnemosine.db.user_db import current_active_user, fastapi_users  # noqa: E402
from mnemosine.models.user import User as UserModel  # noqa: E402, F401

# Re-export for use in routers — avoids importing from user_db directly.
get_current_user = current_active_user

# Optional variant: returns None instead of raising 401 when no token is present.
# Used in endpoints that support multiple auth methods (master key, JWT, API key).
get_current_user_optional = fastapi_users.current_user(active=True, optional=True)
