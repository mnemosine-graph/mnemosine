from __future__ import annotations

import structlog
from fastapi import APIRouter, Depends, HTTPException

from mnemosine.api.deps import get_current_user
from mnemosine.db.postgres import execute, fetch_one
from mnemosine.models.user import User

logger = structlog.get_logger()
router = APIRouter(prefix="/me", tags=["me"])


@router.get("")
async def get_me(user: User = Depends(get_current_user)) -> dict:  # noqa: B008
    """Return user profile with current limit usage.

    Args:
        user: Authenticated user from JWT.

    Returns:
        Profile dict with id, email, display_name, avatar_url, tier, and limits.

    Raises:
        HTTPException: 404 if user limits not found.
    """
    user_id = str(user.id)

    row = await fetch_one(
        """
        SELECT
            ul.tier,
            ul.max_graphs,
            ul.max_api_keys,
            ul.max_ingestion_jobs_per_month,
            (SELECT COUNT(*) FROM mnemosine_mgmt.graphs WHERE owner_id = $1) AS graphs_used,
            (SELECT COUNT(*) FROM mnemosine_mgmt.api_keys WHERE owner_id = $1) AS api_keys_used,
            (
                SELECT COUNT(*)
                FROM mnemosine_mgmt.ingestion_jobs ij
                JOIN mnemosine_mgmt.graphs g ON ij.graph_id = g.id
                WHERE g.owner_id = $1
                  AND date_trunc('month', ij.created_at) = date_trunc('month', now())
            ) AS ingestion_jobs_this_month
        FROM mnemosine_mgmt.user_limits ul
        WHERE ul.user_id = $1
        """,
        user_id,
    )
    if row is None:
        raise HTTPException(status_code=404, detail="User limits not found")

    return {
        "id": user_id,
        "email": user.email,
        "display_name": user.display_name,
        "avatar_url": user.avatar_url,
        "tier": row["tier"],
        "limits": {
            "max_graphs": row["max_graphs"],
            "graphs_used": row["graphs_used"],
            "max_api_keys": row["max_api_keys"],
            "api_keys_used": row["api_keys_used"],
            "max_ingestion_jobs_per_month": row["max_ingestion_jobs_per_month"],
            "ingestion_jobs_this_month": row["ingestion_jobs_this_month"],
        },
    }


@router.delete("", status_code=202)
async def delete_me(user: User = Depends(get_current_user)) -> dict:  # noqa: B008
    """Initiate async account deletion. Marks account inactive immediately.

    Args:
        user: Authenticated user from JWT.

    Returns:
        Accepted response — deletion runs asynchronously.
    """
    from mnemosine.tasks.user import delete_user_account

    user_id = str(user.id)

    # Mark inactive immediately so subsequent requests return 401
    await execute(
        "UPDATE mnemosine_mgmt.users SET is_active = false WHERE id = $1", user_id
    )

    delete_user_account.delay(user_id)
    logger.info("user.deletion.queued", user_id=user_id)
    return {"message": "Account deletion in progress"}
