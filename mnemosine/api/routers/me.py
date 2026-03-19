from __future__ import annotations

import json

import structlog
from fastapi import APIRouter, Depends, HTTPException

from mnemosine.api.deps import get_current_user
from mnemosine.db.postgres import execute, fetch_one
from mnemosine.models.graph import LLMConfig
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


def _mask_api_key(key: str) -> str:
    """Return a masked version of an API key showing only the last 4 chars.

    Args:
        key: The API key to mask.

    Returns:
        Masked key string.
    """
    if len(key) <= 4:
        return "****"
    return f"...{key[-4:]}"


def _mask_llm_config(config: dict) -> dict:
    """Return a copy of the LLMConfig dict with api_key fields masked.

    Args:
        config: LLMConfig dict with extraction and embedding sections.

    Returns:
        Copy of config with api_key values replaced by masked versions.
    """
    result = {}
    for section in ("extraction", "embedding"):
        if section in config:
            result[section] = {
                **config[section],
                "api_key": _mask_api_key(config[section].get("api_key", "")),
            }
    return result


@router.get("/llm-config")
async def get_llm_config(user: User = Depends(get_current_user)) -> dict:  # noqa: B008
    """Return the user's default LLM config with API keys masked.

    Args:
        user: Authenticated user from JWT.

    Returns:
        LLMConfig dict with masked api_key fields.

    Raises:
        HTTPException: 404 if no config has been set.
    """
    row = await fetch_one(
        "SELECT llm_config FROM mnemosine_mgmt.user_llm_config WHERE user_id = $1",
        str(user.id),
    )
    if row is None:
        raise HTTPException(status_code=404, detail="No LLM config set")
    raw = row["llm_config"]
    config = raw if isinstance(raw, dict) else json.loads(raw)
    return _mask_llm_config(config)


@router.put("/llm-config")
async def put_llm_config(
    body: LLMConfig,
    user: User = Depends(get_current_user),  # noqa: B008
) -> dict:
    """Set or update the user's default LLM config.

    Both extraction.api_key and embedding.api_key must be non-empty.
    The UI must always send the full key when saving.

    Args:
        body: Full LLMConfig (extraction + embedding).
        user: Authenticated user from JWT.

    Returns:
        Stored config with masked api_key fields.

    Raises:
        HTTPException: 422 if api_key is empty in either provider config.
    """
    if not body.extraction.api_key:
        raise HTTPException(status_code=422, detail="extraction.api_key must not be empty")
    if not body.embedding.api_key:
        raise HTTPException(status_code=422, detail="embedding.api_key must not be empty")
    await execute(
        """
        INSERT INTO mnemosine_mgmt.user_llm_config (user_id, llm_config, updated_at)
        VALUES ($1, $2, now())
        ON CONFLICT (user_id) DO UPDATE SET llm_config = EXCLUDED.llm_config, updated_at = now()
        """,
        str(user.id),
        json.dumps(body.model_dump()),
    )
    return _mask_llm_config(body.model_dump())


@router.delete("/llm-config", status_code=204)
async def delete_llm_config(user: User = Depends(get_current_user)) -> None:  # noqa: B008
    """Remove the user's default LLM config.

    Args:
        user: Authenticated user from JWT.
    """
    await execute(
        "DELETE FROM mnemosine_mgmt.user_llm_config WHERE user_id = $1", str(user.id)
    )
