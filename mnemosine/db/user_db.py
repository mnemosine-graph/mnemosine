from __future__ import annotations

import uuid
from collections.abc import AsyncGenerator
from typing import Any

import structlog
from fastapi import Depends
from fastapi_users import BaseUserManager, FastAPIUsers, UUIDIDMixin
from fastapi_users.authentication import AuthenticationBackend, BearerTransport, JWTStrategy
from fastapi_users.db import SQLAlchemyUserDatabase
from httpx_oauth.clients.github import GitHubOAuth2
from httpx_oauth.clients.google import GoogleOAuth2
from sqlalchemy import update as sa_update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from mnemosine.config import settings
from mnemosine.models.user import OAuthAccount, User

logger = structlog.get_logger()

# SQLAlchemy async engine — used only for user/oauth tables.
# All existing queries continue to use the asyncpg pool in mnemosine/db/postgres.py.
engine = create_async_engine(settings.sqlalchemy_url)
async_session_maker = async_sessionmaker(engine, expire_on_commit=False)


async def get_async_session() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async SQLAlchemy session."""
    async with async_session_maker() as session:
        yield session


async def get_user_db(
    session: AsyncSession = Depends(get_async_session),  # noqa: B008
) -> AsyncGenerator[SQLAlchemyUserDatabase[User, uuid.UUID], None]:
    """FastAPI dependency: yield SQLAlchemy user DB adapter."""
    yield SQLAlchemyUserDatabase(session, User, OAuthAccount)


class UserManager(UUIDIDMixin, BaseUserManager[User, uuid.UUID]):
    """Custom UserManager — hooks for post-registration actions."""

    reset_password_token_secret = settings.jwt_secret
    verification_token_secret = settings.jwt_secret

    async def on_after_oauth_associate(
        self, user: User, oauth_account: Any, request: Any = None
    ) -> None:
        """Populate display_name from email prefix on first OAuth association."""
        if not user.display_name:
            display_name = user.email.split("@")[0] if user.email else None
            if not display_name:
                return
            async with async_session_maker() as session:
                await session.execute(
                    sa_update(User)
                    .where(User.id == user.id)  # type: ignore[arg-type]
                    .values(display_name=display_name)
                )
                await session.commit()
            logger.info("user.oauth_associated", user_id=str(user.id), display_name=display_name)
        else:
            logger.debug("user.oauth_associated.skipped", user_id=str(user.id))

    async def on_after_register(self, user: User, request: Any = None) -> None:
        """Create user_limits row with free-tier defaults after registration."""
        from mnemosine.db.postgres import execute

        await execute(
            """
            INSERT INTO mnemosine_mgmt.user_limits
                (user_id, tier, max_graphs, max_api_keys, max_ingestion_jobs_per_month)
            VALUES ($1, 'free', $2, $3, $4)
            ON CONFLICT (user_id) DO NOTHING
            """,
            str(user.id),
            settings.free_tier_max_graphs,
            settings.free_tier_max_api_keys,
            settings.free_tier_max_ingestion_jobs_per_month,
        )
        logger.info("user.registered", user_id=str(user.id), email=user.email)


async def get_user_manager(
    user_db: SQLAlchemyUserDatabase = Depends(get_user_db),  # noqa: B008
) -> AsyncGenerator[UserManager, None]:
    """FastAPI dependency: yield UserManager."""
    yield UserManager(user_db)


def get_jwt_strategy() -> JWTStrategy:
    """Return a JWT strategy configured from settings."""
    return JWTStrategy(secret=settings.jwt_secret, lifetime_seconds=settings.jwt_expiry_seconds)


# Auth backend
bearer_transport = BearerTransport(tokenUrl="auth/token")
auth_backend = AuthenticationBackend(
    name="jwt",
    transport=bearer_transport,
    get_strategy=get_jwt_strategy,
)

# OAuth clients — only created if credentials are configured
google_oauth_client: GoogleOAuth2 | None = (
    GoogleOAuth2(settings.google_client_id, settings.google_client_secret)
    if settings.google_client_id
    else None
)
github_oauth_client: GitHubOAuth2 | None = (
    GitHubOAuth2(settings.github_client_id, settings.github_client_secret)
    if settings.github_client_id
    else None
)

# FastAPIUsers instance
fastapi_users = FastAPIUsers[User, uuid.UUID](get_user_manager, [auth_backend])

# Reusable current user dependency
current_active_user = fastapi_users.current_user(active=True)
