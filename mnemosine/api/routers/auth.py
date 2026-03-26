from __future__ import annotations

import json
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import structlog
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from mnemosine.config import settings

logger = structlog.get_logger()

router = APIRouter(prefix="/auth", tags=["auth"])


@asynccontextmanager
async def get_redis() -> AsyncGenerator:
    """Yield a Redis client from the configured Redis URL."""
    import redis.asyncio as aioredis

    client = aioredis.from_url(settings.redis_url, decode_responses=False)
    try:
        yield client
    finally:
        await client.aclose()


async def create_otp(jwt_token: str) -> str:
    """Store a one-time-password in Redis that maps to a JWT.

    Args:
        jwt_token: The JWT to wrap in a one-time code.

    Returns:
        A UUID string that can be exchanged for the JWT within otp_ttl_seconds.
    """
    otp = str(uuid.uuid4())
    async with get_redis() as redis:
        await redis.set(
            f"otp:{otp}",
            json.dumps({"jwt": jwt_token}),
            ex=settings.otp_ttl_seconds,
        )
    return otp


class TokenRequest(BaseModel):
    otp: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


@router.post("/token", response_model=TokenResponse)
async def exchange_otp_for_token(body: TokenRequest) -> TokenResponse:
    """Exchange a one-time OTP for a JWT. OTP is invalidated after first use.

    Args:
        body: Request containing the OTP string.

    Returns:
        JWT access token.

    Raises:
        HTTPException: 401 if OTP is unknown or expired.
    """
    async with get_redis() as redis:
        raw = await redis.get(f"otp:{body.otp}")
        if raw is None:
            raise HTTPException(status_code=401, detail="Invalid or expired OTP")
        await redis.delete(f"otp:{body.otp}")

    data = json.loads(raw)
    return TokenResponse(access_token=data["jwt"])


def _spa_url(path: str) -> str:
    """Build absolute URL for SPA path, respecting FRONTEND_BASE_URL.

    In production FRONTEND_BASE_URL is empty and the redirect is relative
    (same-origin). In development set FRONTEND_BASE_URL=http://localhost:3000
    so the redirect lands on the Vite dev server instead of the API server.

    Args:
        path: SPA path, e.g. "/admin/auth/callback?otp=xxx".

    Returns:
        Absolute URL if FRONTEND_BASE_URL is set, otherwise the path as-is.
    """
    base = settings.frontend_base_url.rstrip("/")
    return f"{base}{path}" if base else path
