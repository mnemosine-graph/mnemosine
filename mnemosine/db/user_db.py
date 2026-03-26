from __future__ import annotations

import uuid
from collections.abc import AsyncGenerator
from typing import Any

import structlog
from fastapi import Depends, Response
from fastapi.responses import RedirectResponse
from fastapi_users import BaseUserManager, FastAPIUsers, UUIDIDMixin
from fastapi_users.authentication import AuthenticationBackend, BearerTransport, JWTStrategy
from fastapi_users.authentication.transport import TransportLogoutNotSupportedError
from fastapi_users.authentication.transport.base import Transport
from fastapi_users.db import SQLAlchemyUserDatabase
from fastapi_users.openapi import OpenAPIResponseType
from httpx_oauth.clients.github import GitHubOAuth2
from httpx_oauth.clients.google import GoogleOAuth2
from httpx_oauth.exceptions import GetIdEmailError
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


class OTPRedirectTransport(Transport):
    """Transport that wraps the JWT in a Redis OTP and redirects the browser to the SPA.

    Used exclusively for the OAuth2 flow. After fastapi-users verifies the OAuth
    callback and mints a JWT, this transport:
      1. Stores the JWT in Redis under a short-lived one-time token (OTP).
      2. Redirects the browser to <frontend>/admin/auth/callback?otp=<code>.
    The SPA then exchanges the OTP for the JWT via POST /auth/token, so the JWT
    never appears in the browser URL or history.
    """

    # fastapi-users requires a scheme attribute for OpenAPI security docs.
    # We reuse BearerTransport's OAuth2 scheme (read-only; not used for OAuth login flow).
    scheme = BearerTransport(tokenUrl="auth/token").scheme

    async def get_login_response(self, token: str) -> Response:
        """Create OTP in Redis and redirect browser to SPA callback URL."""
        from mnemosine.api.routers.auth import _spa_url, create_otp

        otp = await create_otp(token)
        return RedirectResponse(url=_spa_url(f"/admin/auth/callback?otp={otp}"))

    async def get_logout_response(self) -> Response:
        """Logout not applicable for the OAuth redirect transport."""
        raise TransportLogoutNotSupportedError

    @staticmethod
    def get_openapi_login_responses_success() -> OpenAPIResponseType:
        return {}

    @staticmethod
    def get_openapi_logout_responses_success() -> OpenAPIResponseType:
        return {}


# Auth backend — used exclusively for the OAuth2 social-login flow.
# Regular API access uses X-API-Key / X-Master-Key headers (see deps.py).
auth_backend = AuthenticationBackend(
    name="jwt",
    transport=OTPRedirectTransport(),
    get_strategy=get_jwt_strategy,
)

class _GoogleOIDC(GoogleOAuth2):
    """GoogleOAuth2 that uses the standard OIDC userinfo endpoint.

    httpx_oauth v0.16+ switched to the Google People API
    (people.googleapis.com/v1/people/me) which must be explicitly enabled in
    Google Cloud Console. This subclass overrides get_id_email to call the
    standard OpenID Connect userinfo endpoint instead — no extra API setup
    required, and the response is the same as any OIDC provider.
    """

    async def get_id_email(self, token: str) -> tuple[str, str | None]:
        """Return (sub, email) from the OIDC userinfo endpoint."""
        async with self.get_httpx_client() as client:
            response = await client.get(
                "https://openidconnect.googleapis.com/v1/userinfo",
                headers={**self.request_headers, "Authorization": f"Bearer {token}"},
            )
        if response.status_code >= 400:
            raise GetIdEmailError(response=response)
        data: dict[str, Any] = response.json()
        return data["sub"], data.get("email")


# OAuth clients — only created if credentials are configured
google_oauth_client: _GoogleOIDC | None = (
    _GoogleOIDC(settings.google_client_id, settings.google_client_secret)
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
