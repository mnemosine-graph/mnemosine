# Phase 1: User Auth & BYOK Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add OAuth user accounts (Google + GitHub), JWT sessions, free-tier limits, and BYOK LLM config defaults to Mnemosine.

**Architecture:** Hybrid auth — master key for platform operators (unchanged), JWT for self-service SaaS users. FastAPI-Users (SQLAlchemy async + asyncpg driver) manages OAuth and JWT alongside the existing raw asyncpg pool. New `users` table links to `graphs`/`api_keys` via `owner_id`. Free-tier limits are enforced at API level via COUNT queries. BYOK LLM config stored per-user, inherited by new graphs.

**Tech Stack:** `fastapi-users[sqlalchemy]`, `httpx-oauth`, `redis.asyncio` (already in stack via Celery), SQLAlchemy 2.0 async, React + TypeScript (Admin UI)

**Spec:** `docs/plans/2026-03-18-phase1-auth-byok-design.md`

---

## File Map

**New backend files:**
- `mnemosine/db/migrations/006_user_auth.sql` — creates users, oauth_accounts, user_limits, user_llm_config; alters graphs, api_keys
- `mnemosine/models/user.py` — SQLAlchemy ORM models (User, OAuthAccount) + Pydantic schemas
- `mnemosine/db/user_db.py` — SQLAlchemy async engine, UserDatabase adapter, UserManager, FastAPIUsers instance, JWT backend, OAuth clients
- `mnemosine/api/routers/auth.py` — GET /auth/{provider}, GET /auth/{provider}/callback, POST /auth/token (OTP exchange)
- `mnemosine/api/routers/me.py` — GET /me, DELETE /me, GET/PUT/DELETE /me/llm-config
- `mnemosine/tasks/user.py` — Celery task for async account deletion
- `tests/unit/test_auth.py`
- `tests/unit/test_me.py`
- `tests/unit/test_graphs_user.py`
- `tests/unit/test_api_keys_user.py`

**Modified backend files:**
- `pyproject.toml` — add fastapi-users[sqlalchemy], httpx-oauth
- `mnemosine/config.py` — add OAuth, JWT, free-tier limit settings
- `mnemosine/api/main.py` — init SQLAlchemy engine in lifespan, register auth + me routers
- `mnemosine/api/deps.py` — add `get_current_user` JWT dependency
- `mnemosine/api/routers/graphs.py` — JWT auth + owner_id scoping + limits + llm_config inheritance
- `mnemosine/api/routers/api_keys.py` — JWT auth + owner_id scoping + limits

**New Admin UI files:**
- `admin-ui/src/pages/MePage.tsx`

**Modified Admin UI files:**
- `admin-ui/src/api/types.ts` — add User, UserLimits, LLMConfigMasked types
- `admin-ui/src/api/client.ts` — add JWT Bearer auth type + /me methods
- `admin-ui/src/hooks/useAuth.tsx` — add JWT mode, OTP exchange, localStorage
- `admin-ui/src/App.tsx` — add /me route, /auth/callback route, OAuth-first auth guard
- `admin-ui/src/pages/LoginPage.tsx` — replace key input with OAuth buttons
- `admin-ui/src/components/layout/Navbar.tsx` (or AppLayout) — add user avatar + menu

---

## Task 1: Dependencies and Config

**Files:**
- Modify: `pyproject.toml`
- Modify: `mnemosine/config.py`

- [ ] **Step 1: Add Python dependencies**

```bash
uv add "fastapi-users[sqlalchemy]" httpx-oauth
```

Expected: `pyproject.toml` updated, packages installed in `.venv`.

- [ ] **Step 2: Extend config with OAuth, JWT, and limit settings**

Replace `mnemosine/config.py` with:

```python
from __future__ import annotations

from pydantic import model_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql://mnemosine:mnemosine@localhost:5432/mnemosine"
    redis_url: str = "redis://localhost:6379/0"
    log_format: str = "console"
    master_key: str  # required — service will not start without MASTER_KEY

    # OAuth providers (leave empty to disable)
    google_client_id: str = ""
    google_client_secret: str = ""
    github_client_id: str = ""
    github_client_secret: str = ""

    # JWT — always required (generate with: openssl rand -hex 32)
    jwt_secret: str = "changeme-set-JWT_SECRET-env-var"
    jwt_expiry_seconds: int = 604800  # 7 days

    # OTP TTL (seconds) for post-OAuth token exchange
    otp_ttl_seconds: int = 30

    # Free tier limits
    free_tier_max_graphs: int = 3
    free_tier_max_api_keys: int = 5
    free_tier_max_ingestion_jobs_per_month: int = 50

    model_config = {"env_file": ".env"}

    @property
    def sqlalchemy_url(self) -> str:
        """SQLAlchemy async URL derived from database_url."""
        return self.database_url.replace("postgresql://", "postgresql+asyncpg://", 1)

    @model_validator(mode="after")
    def validate_oauth_secrets(self) -> Settings:
        """If a client_id is set, its secret must be set too."""
        if self.google_client_id and not self.google_client_secret:
            raise ValueError("GOOGLE_CLIENT_SECRET must be set when GOOGLE_CLIENT_ID is set")
        if self.github_client_id and not self.github_client_secret:
            raise ValueError("GITHUB_CLIENT_SECRET must be set when GITHUB_CLIENT_ID is set")
        return self


settings = Settings()  # type: ignore[call-arg]
```

- [ ] **Step 3: Verify lint passes**

```bash
task lint
```

Expected: no errors.

- [ ] **Step 4: Commit**

```bash
git add pyproject.toml mnemosine/config.py
git commit -m "feat(auth): add OAuth/JWT config settings and fastapi-users deps"
```

---

## Task 2: Database Migration 006

**Files:**
- Create: `mnemosine/db/migrations/006_user_auth.sql`

- [ ] **Step 1: Write the migration**

```sql
-- 006_user_auth.sql

-- FastAPI-Users requires hashed_password, is_verified, is_superuser even in OAuth-only setups.
-- display_name and avatar_url are custom fields added to the base model.
CREATE TABLE IF NOT EXISTS mnemosine_mgmt.users (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email           TEXT UNIQUE NOT NULL,
    hashed_password TEXT NOT NULL DEFAULT '',  -- unused in OAuth-only mode
    is_active       BOOLEAN NOT NULL DEFAULT true,
    is_superuser    BOOLEAN NOT NULL DEFAULT false,
    is_verified     BOOLEAN NOT NULL DEFAULT true,  -- auto-verified via OAuth
    display_name    TEXT,
    avatar_url      TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS mnemosine_mgmt.oauth_accounts (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id       UUID NOT NULL REFERENCES mnemosine_mgmt.users(id) ON DELETE CASCADE,
    oauth_name    TEXT NOT NULL,
    account_id    TEXT NOT NULL,
    access_token  TEXT NOT NULL,
    expires_at    INTEGER,
    refresh_token TEXT,
    UNIQUE (oauth_name, account_id)
);

CREATE TABLE IF NOT EXISTS mnemosine_mgmt.user_limits (
    user_id                        UUID PRIMARY KEY REFERENCES mnemosine_mgmt.users(id) ON DELETE CASCADE,
    tier                           TEXT NOT NULL DEFAULT 'free',
    max_graphs                     INTEGER NOT NULL DEFAULT 3,
    max_api_keys                   INTEGER NOT NULL DEFAULT 5,
    max_ingestion_jobs_per_month   INTEGER NOT NULL DEFAULT 50
);

CREATE TABLE IF NOT EXISTS mnemosine_mgmt.user_llm_config (
    user_id    UUID PRIMARY KEY REFERENCES mnemosine_mgmt.users(id) ON DELETE CASCADE,
    llm_config JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE mnemosine_mgmt.graphs
    ADD COLUMN IF NOT EXISTS owner_id UUID REFERENCES mnemosine_mgmt.users(id) ON DELETE SET NULL;

ALTER TABLE mnemosine_mgmt.api_keys
    ADD COLUMN IF NOT EXISTS owner_id UUID REFERENCES mnemosine_mgmt.users(id) ON DELETE CASCADE;

CREATE INDEX IF NOT EXISTS users_email_idx ON mnemosine_mgmt.users (email);
CREATE INDEX IF NOT EXISTS graphs_owner_id_idx ON mnemosine_mgmt.graphs (owner_id);
CREATE INDEX IF NOT EXISTS api_keys_owner_id_idx ON mnemosine_mgmt.api_keys (owner_id);
```

- [ ] **Step 2: Apply migration**

```bash
task migrate
```

Expected: migration runs without errors. Verify with:
```bash
docker compose exec postgres psql -U mnemosine -d mnemosine -c "\dt mnemosine_mgmt.*"
```
Expected: `users`, `oauth_accounts`, `user_limits`, `user_llm_config` listed.

- [ ] **Step 3: Commit**

```bash
git add mnemosine/db/migrations/006_user_auth.sql
git commit -m "feat(auth): add migration 006 for user auth tables"
```

---

## Task 3: User Models and FastAPI-Users Setup

**Files:**
- Create: `mnemosine/models/user.py`
- Create: `mnemosine/db/user_db.py`
- Create: `tests/unit/test_user_db.py`

- [ ] **Step 1: Write failing test for user upsert idempotency**

Create `tests/unit/test_user_db.py`:

```python
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from mnemosine.db.user_db import get_user_manager


@pytest.mark.asyncio
async def test_get_user_manager_returns_manager() -> None:
    """get_user_manager dependency yields a UserManager instance."""
    from mnemosine.db.user_db import UserManager

    mock_session = AsyncMock()
    mock_db = AsyncMock()

    with patch("mnemosine.db.user_db.get_async_session") as mock_session_ctx:
        mock_session_ctx.return_value.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

        manager_gen = get_user_manager(mock_db)
        manager = await manager_gen.__anext__()
        assert isinstance(manager, UserManager)
```

- [ ] **Step 2: Run test to verify it fails**

```bash
uv run pytest tests/unit/test_user_db.py -v
```

Expected: `ImportError` or `ModuleNotFoundError` on `mnemosine.db.user_db`.

- [ ] **Step 3: Create User SQLAlchemy models**

Create `mnemosine/models/user.py`:

```python
from __future__ import annotations

import uuid
from datetime import datetime

from fastapi_users.db import SQLAlchemyBaseOAuthAccountTableUUID, SQLAlchemyBaseUserTableUUID
from sqlalchemy import Boolean, DateTime, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class OAuthAccount(SQLAlchemyBaseOAuthAccountTableUUID, Base):
    __tablename__ = "oauth_accounts"
    __table_args__ = {"schema": "mnemosine_mgmt"}


class User(SQLAlchemyBaseUserTableUUID, Base):
    __tablename__ = "users"
    __table_args__ = {"schema": "mnemosine_mgmt"}

    display_name: Mapped[str | None] = mapped_column(String, nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    oauth_accounts: Mapped[list[OAuthAccount]] = relationship(
        "OAuthAccount", lazy="joined"
    )
```

- [ ] **Step 4: Create FastAPI-Users setup**

Create `mnemosine/db/user_db.py`:

```python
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
    session: AsyncSession = Depends(get_async_session),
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
        """Populate display_name and avatar_url from OAuth profile on first association."""
        # FastAPI-Users stores the raw OAuth response in oauth_account.
        # Extract profile fields if not already set.
        if not user.display_name and hasattr(oauth_account, "account_email"):
            from sqlalchemy import update as sa_update
            async with async_session_maker() as session:
                # Attempt to fetch display_name from the OAuth provider's user info
                # stored in account_id/access_token. For Google, the access_token
                # can be used to call userinfo endpoint. For simplicity in v1,
                # set display_name from the email prefix if not already set.
                display_name = user.email.split("@")[0]
                await session.execute(
                    sa_update(User)
                    .where(User.id == user.id)
                    .values(display_name=display_name)
                )
                await session.commit()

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
    user_db: SQLAlchemyUserDatabase = Depends(get_user_db),
) -> AsyncGenerator[UserManager, None]:
    """FastAPI dependency: yield UserManager."""
    yield UserManager(user_db)


# JWT strategy
def get_jwt_strategy() -> JWTStrategy:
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
```

- [ ] **Step 5: Run test to verify it passes**

```bash
uv run pytest tests/unit/test_user_db.py -v
```

Expected: PASS.

- [ ] **Step 6: Run lint**

```bash
task lint
```

Expected: no errors.

- [ ] **Step 7: Commit**

```bash
git add mnemosine/models/user.py mnemosine/db/user_db.py tests/unit/test_user_db.py
git commit -m "feat(auth): add User model and FastAPI-Users setup"
```

---

## Task 4: Auth Router (OAuth + OTP Token Exchange)

**Files:**
- Create: `mnemosine/api/routers/auth.py`
- Create: `tests/unit/test_auth.py`
- Modify: `mnemosine/api/main.py`

- [ ] **Step 1: Write failing tests**

Create `tests/unit/test_auth.py`:

```python
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def app():
    from mnemosine.api.main import app
    return app


@pytest.mark.asyncio
async def test_token_exchange_invalid_otp() -> None:
    """POST /auth/token with unknown OTP returns 401."""
    from fastapi.testclient import TestClient
    from mnemosine.api.main import app

    with patch("mnemosine.api.routers.auth.get_redis") as mock_redis:
        mock_redis.return_value.__aenter__ = AsyncMock(return_value=AsyncMock(get=AsyncMock(return_value=None)))
        mock_redis.return_value.__aexit__ = AsyncMock(return_value=False)
        client = TestClient(app)
        resp = client.post("/auth/token", json={"otp": "nonexistent-otp"})
        assert resp.status_code == 401


@pytest.mark.asyncio
async def test_token_exchange_valid_otp() -> None:
    """POST /auth/token with valid OTP returns access_token and deletes OTP."""
    import json
    from fastapi.testclient import TestClient
    from mnemosine.api.main import app

    mock_redis_client = AsyncMock()
    mock_redis_client.get = AsyncMock(return_value=json.dumps({"jwt": "test.jwt.token"}).encode())
    mock_redis_client.delete = AsyncMock()

    with patch("mnemosine.api.routers.auth.get_redis") as mock_redis:
        mock_redis.return_value.__aenter__ = AsyncMock(return_value=mock_redis_client)
        mock_redis.return_value.__aexit__ = AsyncMock(return_value=False)
        client = TestClient(app)
        resp = client.post("/auth/token", json={"otp": "valid-otp"})
        assert resp.status_code == 200
        assert resp.json()["access_token"] == "test.jwt.token"
        mock_redis_client.delete.assert_called_once()
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
uv run pytest tests/unit/test_auth.py -v
```

Expected: FAIL with ImportError on `mnemosine.api.routers.auth`.

- [ ] **Step 3: Create auth router**

Create `mnemosine/api/routers/auth.py`:

```python
from __future__ import annotations

import json
import uuid
from contextlib import asynccontextmanager
from collections.abc import AsyncGenerator

import structlog
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from mnemosine.config import settings

logger = structlog.get_logger()

router = APIRouter(prefix="/auth", tags=["auth"])


@asynccontextmanager
async def get_redis() -> AsyncGenerator:
    """Yield a Redis client from the Celery broker URL."""
    import redis.asyncio as aioredis

    client = aioredis.from_url(settings.redis_url, decode_responses=False)
    try:
        yield client
    finally:
        await client.aclose()


async def create_otp(jwt_token: str) -> str:
    """Store a one-time-password in Redis that maps to a JWT. Returns the OTP."""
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
```

- [ ] **Step 4: Register router and OAuth routes in main.py**

In `mnemosine/api/main.py`, update the lifespan and add the auth router. Also add OAuth callback routes if providers are configured.

Add to imports:
```python
from mnemosine.api.routers import auth, me
from mnemosine.db.user_db import (
    auth_backend,
    engine,
    fastapi_users,
    get_user_manager,
    github_oauth_client,
    google_oauth_client,
)
from mnemosine.models.user import Base
```

Replace the lifespan:
```python
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Manage asyncpg pool and SQLAlchemy engine lifecycle."""
    await get_pool()
    async with engine.begin() as conn:
        # Ensure SQLAlchemy knows the schema but doesn't create tables
        # (migration handles DDL). This just validates the connection.
        pass
    logger.info("app.started")
    yield
    await close_pool()
    await engine.dispose()
    logger.info("app.stopped")
```

Add router registrations after existing routers:
```python
app.include_router(auth.router)
app.include_router(me.router)

# OAuth routes — only included if providers are configured
if google_oauth_client is not None:
    app.include_router(
        fastapi_users.get_oauth_router(
            google_oauth_client,
            auth_backend,
            settings.jwt_secret,
            associate_by_email=True,
            is_verified_by_default=True,
        ),
        prefix="/auth/google",
        tags=["auth"],
    )

if github_oauth_client is not None:
    app.include_router(
        fastapi_users.get_oauth_router(
            github_oauth_client,
            auth_backend,
            settings.jwt_secret,
            associate_by_email=True,
            is_verified_by_default=True,
        ),
        prefix="/auth/github",
        tags=["auth"],
    )
```

**Note:** FastAPI-Users OAuth router handles `/authorize` and `/callback` automatically. The callback will return the JWT directly. To integrate the OTP redirect pattern, we override the callback behavior by adding a custom wrapper in `auth.py` — see Step 5.

- [ ] **Step 5: Add OTP wrap endpoints to prevent JWT in URL**

The spec requires that the JWT never appear in the browser URL (§3.2). FastAPI-Users' OAuth callback redirects to `?access_token=<jwt>` by default — we intercept this at a backend endpoint that wraps the JWT in a short-lived OTP before forwarding to the SPA.

Append to `mnemosine/api/routers/auth.py`:

```python
from fastapi import Request
from fastapi.responses import RedirectResponse


@router.get("/google/wrap")
async def google_oauth_wrap(request: Request) -> RedirectResponse:
    """Intercept FastAPI-Users' JWT redirect, wrap in OTP, redirect to SPA.

    FastAPI-Users calls this URL after /auth/google/callback with ?access_token=<jwt>.
    We create an OTP, store the JWT in Redis, and redirect to the SPA with ?otp=<code>
    so the JWT never appears in the browser history.

    Args:
        request: Incoming request with access_token query param.

    Returns:
        Redirect to /admin/auth/callback?otp=<code>
    """
    jwt_token = request.query_params.get("access_token")
    if not jwt_token:
        return RedirectResponse(url="/admin/login?error=oauth_failed")
    otp = await create_otp(jwt_token)
    return RedirectResponse(url=f"/admin/auth/callback?otp={otp}")


@router.get("/github/wrap")
async def github_oauth_wrap(request: Request) -> RedirectResponse:
    """Same OTP wrap pattern for GitHub OAuth.

    Args:
        request: Incoming request with access_token query param.

    Returns:
        Redirect to /admin/auth/callback?otp=<code>
    """
    jwt_token = request.query_params.get("access_token")
    if not jwt_token:
        return RedirectResponse(url="/admin/login?error=oauth_failed")
    otp = await create_otp(jwt_token)
    return RedirectResponse(url=f"/admin/auth/callback?otp={otp}")
```

In `main.py`, set the `redirect_url` for each OAuth router to the wrap endpoint so FastAPI-Users redirects there after callback:

```python
if google_oauth_client is not None:
    app.include_router(
        fastapi_users.get_oauth_router(
            google_oauth_client,
            auth_backend,
            settings.jwt_secret,
            redirect_url="/auth/google/wrap",  # <-- wrap endpoint
            associate_by_email=True,
            is_verified_by_default=True,
        ),
        prefix="/auth/google",
        tags=["auth"],
    )

if github_oauth_client is not None:
    app.include_router(
        fastapi_users.get_oauth_router(
            github_oauth_client,
            auth_backend,
            settings.jwt_secret,
            redirect_url="/auth/github/wrap",  # <-- wrap endpoint
            associate_by_email=True,
            is_verified_by_default=True,
        ),
        prefix="/auth/github",
        tags=["auth"],
    )
```

- [ ] **Step 6: Run all auth tests**

```bash
uv run pytest tests/unit/test_auth.py tests/unit/test_user_db.py -v
```

Expected: all PASS.

- [ ] **Step 7: Commit**

```bash
git add mnemosine/api/routers/auth.py mnemosine/api/main.py tests/unit/test_auth.py
git commit -m "feat(auth): add auth router with OTP token exchange and OAuth integration"
```

---

## Task 5: /me Router (Profile + Account Deletion)

**Files:**
- Create: `mnemosine/api/routers/me.py`
- Create: `mnemosine/tasks/user.py`
- Create: `tests/unit/test_me.py`
- Modify: `mnemosine/api/deps.py`

- [ ] **Step 1: Add get_current_user dependency to deps.py**

Append to `mnemosine/api/deps.py`:

```python
from mnemosine.db.user_db import current_active_user
from mnemosine.models.user import User

# Re-export for use in routers — avoids importing from user_db directly.
get_current_user = current_active_user
```

- [ ] **Step 2: Write failing tests**

Create `tests/unit/test_me.py`:

```python
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from mnemosine.api.main import app


def _make_user(user_id: str = None) -> object:
    from mnemosine.models.user import User
    u = User()
    u.id = uuid.UUID(user_id or "00000000-0000-0000-0000-000000000001")
    u.email = "test@example.com"
    u.display_name = "Test User"
    u.avatar_url = None
    u.is_active = True
    return u


@pytest.mark.asyncio
async def test_get_me_returns_profile_and_limits() -> None:
    """GET /me returns user profile and current limits."""
    user = _make_user()
    user_id_str = str(user.id)

    with (
        patch("mnemosine.api.deps.current_active_user", return_value=user),
        patch("mnemosine.db.postgres.fetch_one") as mock_fetch_one,
        patch("mnemosine.db.postgres.fetch_all") as mock_fetch_all,
    ):
        mock_fetch_one.return_value = {
            "tier": "free",
            "max_graphs": 3,
            "max_api_keys": 5,
            "max_ingestion_jobs_per_month": 50,
        }
        mock_fetch_all.side_effect = [
            [{"count": 1}],  # graphs_used
            [{"count": 2}],  # api_keys_used
            [{"count": 7}],  # jobs_this_month
        ]
        client = TestClient(app)
        resp = client.get("/me", headers={"Authorization": "Bearer fake-jwt"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["email"] == "test@example.com"
        assert data["limits"]["max_graphs"] == 3
        assert data["limits"]["graphs_used"] == 1
```

- [ ] **Step 3: Run test to verify it fails**

```bash
uv run pytest tests/unit/test_me.py::test_get_me_returns_profile_and_limits -v
```

Expected: FAIL.

- [ ] **Step 4: Create Celery deletion task**

Create `mnemosine/tasks/user.py`:

```python
from __future__ import annotations

import structlog
from celery import shared_task

logger = structlog.get_logger()


@shared_task(name="mnemosine.tasks.user.delete_user_account")
def delete_user_account(user_id: str) -> None:
    """Account deletion: drop AGE graphs, clean pgvector, delete user row.

    Uses synchronous psycopg2 (not asyncpg) to avoid asyncio.run() inside Celery,
    which is fragile with non-prefork pools. psycopg2-binary is already a project dep.

    Args:
        user_id: UUID string of the user to delete.
    """
    import psycopg2
    from mnemosine.config import settings

    # Convert asyncpg URL to psycopg2 DSN
    dsn = settings.database_url.replace("postgresql://", "postgresql://", 1)

    logger.info("user.deletion.started", user_id=user_id)

    conn = psycopg2.connect(dsn)
    try:
        with conn.cursor() as cur:
            # 1. Fetch all graph IDs owned by this user
            cur.execute(
                "SELECT id FROM mnemosine_mgmt.graphs WHERE owner_id = %s", (user_id,)
            )
            graph_ids = [str(row[0]) for row in cur.fetchall()]

            # 2. Revoke in-flight Celery ingestion jobs for these graphs
            if graph_ids:
                cur.execute(
                    "SELECT id FROM mnemosine_mgmt.ingestion_jobs "
                    "WHERE graph_id = ANY(%s) AND status IN ('pending', 'running')",
                    (graph_ids,),
                )
                job_ids = [str(row[0]) for row in cur.fetchall()]
                if job_ids:
                    from mnemosine.worker import app as celery_app
                    for job_id in job_ids:
                        celery_app.control.revoke(job_id, terminate=True)
                    logger.info("user.deletion.jobs_revoked", count=len(job_ids))

            # 2. Delete pgvector embeddings for each graph
            for graph_id in graph_ids:
                cur.execute(
                    "DELETE FROM mnemosine_mgmt.node_embeddings WHERE graph_id = %s",
                    (graph_id,),
                )

            # 3. Delete user row — cascades to oauth_accounts, user_limits,
            #    user_llm_config, api_keys (CASCADE), graphs (SET NULL)
            cur.execute("DELETE FROM mnemosine_mgmt.users WHERE id = %s", (user_id,))
            conn.commit()
    finally:
        conn.close()

    # 4. Drop AGE named graphs (requires separate psycopg2 connection per graph
    #    because AGE uses SET search_path which must be per-connection)
    for graph_id in graph_ids:
        try:
            _drop_age_graph_sync(graph_id, dsn)
        except Exception as exc:
            logger.warning("user.deletion.age_drop_failed", graph_id=graph_id, error=str(exc))

    logger.info("user.deletion.completed", user_id=user_id)


def _drop_age_graph_sync(graph_id: str, dsn: str) -> None:
    """Drop a single AGE named graph using a synchronous psycopg2 connection."""
    import psycopg2

    conn = psycopg2.connect(dsn)
    try:
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("LOAD 'age'")
            cur.execute("SET search_path = ag_catalog, '$user', public")
            cur.execute("SELECT drop_graph(%s, true)", (graph_id,))
    finally:
        conn.close()
```

- [ ] **Step 5: Create /me router**

Create `mnemosine/api/routers/me.py`:

```python
from __future__ import annotations

import json

import structlog
from fastapi import APIRouter, Depends, HTTPException

from mnemosine.api.deps import get_current_user
from mnemosine.db.postgres import execute, fetch_all, fetch_one
from mnemosine.models.graph import LLMConfig
from mnemosine.models.user import User

logger = structlog.get_logger()
router = APIRouter(prefix="/me", tags=["me"])


@router.get("")
async def get_me(user: User = Depends(get_current_user)) -> dict:
    """Return user profile with current limit usage.

    Args:
        user: Authenticated user from JWT.

    Returns:
        Profile dict with id, email, display_name, avatar_url, tier, and limits.
    """
    user_id = str(user.id)

    limits_row = await fetch_one(
        "SELECT tier, max_graphs, max_api_keys, max_ingestion_jobs_per_month "
        "FROM mnemosine_mgmt.user_limits WHERE user_id = $1",
        user_id,
    )
    if limits_row is None:
        raise HTTPException(status_code=404, detail="User limits not found")

    graphs_count = await fetch_one(
        "SELECT COUNT(*) AS count FROM mnemosine_mgmt.graphs WHERE owner_id = $1", user_id
    )
    api_keys_count = await fetch_one(
        "SELECT COUNT(*) AS count FROM mnemosine_mgmt.api_keys WHERE owner_id = $1", user_id
    )
    jobs_count = await fetch_one(
        """
        SELECT COUNT(*) AS count
        FROM mnemosine_mgmt.ingestion_jobs ij
        JOIN mnemosine_mgmt.graphs g ON ij.graph_id = g.id
        WHERE g.owner_id = $1
          AND date_trunc('month', ij.created_at) = date_trunc('month', now())
        """,
        user_id,
    )

    return {
        "id": user_id,
        "email": user.email,
        "display_name": user.display_name,
        "avatar_url": user.avatar_url,
        "tier": limits_row["tier"],
        "limits": {
            "max_graphs": limits_row["max_graphs"],
            "graphs_used": graphs_count["count"] if graphs_count else 0,
            "max_api_keys": limits_row["max_api_keys"],
            "api_keys_used": api_keys_count["count"] if api_keys_count else 0,
            "max_ingestion_jobs_per_month": limits_row["max_ingestion_jobs_per_month"],
            "ingestion_jobs_this_month": jobs_count["count"] if jobs_count else 0,
        },
    }


@router.delete("", status_code=202)
async def delete_me(user: User = Depends(get_current_user)) -> dict:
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
```

- [ ] **Step 6: Run tests**

```bash
uv run pytest tests/unit/test_me.py -v
```

Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add mnemosine/api/deps.py mnemosine/api/routers/me.py mnemosine/tasks/user.py tests/unit/test_me.py
git commit -m "feat(auth): add /me router and async account deletion task"
```

---

## Task 6: /me/llm-config Router

**Files:**
- Modify: `mnemosine/api/routers/me.py`
- Modify: `tests/unit/test_me.py`

- [ ] **Step 1: Write failing tests for llm-config endpoints**

Append to `tests/unit/test_me.py`:

```python
@pytest.mark.asyncio
async def test_get_llm_config_not_found() -> None:
    """GET /me/llm-config returns 404 when no config set."""
    user = _make_user()
    with (
        patch("mnemosine.api.deps.current_active_user", return_value=user),
        patch("mnemosine.db.postgres.fetch_one", AsyncMock(return_value=None)),
    ):
        client = TestClient(app)
        resp = client.get("/me/llm-config", headers={"Authorization": "Bearer fake-jwt"})
        assert resp.status_code == 404


@pytest.mark.asyncio
async def test_put_llm_config_stores_config() -> None:
    """PUT /me/llm-config stores config and returns masked api_keys."""
    user = _make_user()
    config = {
        "extraction": {"provider": "openai", "base_url": "https://api.openai.com/v1", "model": "gpt-4o-mini", "api_key": "sk-abcdefgh"},
        "embedding": {"provider": "openai", "base_url": "https://api.openai.com/v1", "model": "text-embedding-3-small", "api_key": "sk-abcdefgh"},
    }
    with (
        patch("mnemosine.api.deps.current_active_user", return_value=user),
        patch("mnemosine.db.postgres.execute", AsyncMock()),
    ):
        client = TestClient(app)
        resp = client.put("/me/llm-config", json=config, headers={"Authorization": "Bearer fake-jwt"})
        assert resp.status_code == 200
        data = resp.json()
        # API keys must be masked in response
        assert data["extraction"]["api_key"] != "sk-abcdefgh"
        assert "****" in data["extraction"]["api_key"]


@pytest.mark.asyncio
async def test_post_graph_inherits_user_llm_config() -> None:
    """POST /graphs without llm_config uses user's default LLM config."""
    # This test belongs in test_graphs_user.py — see Task 8.
    pass
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
uv run pytest tests/unit/test_me.py::test_get_llm_config_not_found tests/unit/test_me.py::test_put_llm_config_stores_config -v
```

Expected: FAIL.

- [ ] **Step 3: Add llm-config endpoints to me.py**

Append to `mnemosine/api/routers/me.py`:

```python
def _mask_api_key(key: str) -> str:
    """Return a masked version of an API key, showing only the last 4 chars."""
    if len(key) <= 4:
        return "****"
    return f"...{key[-4:]}"


def _mask_llm_config(config: dict) -> dict:
    """Return a copy of the LLMConfig dict with api_key fields masked."""
    result = {}
    for section in ("extraction", "embedding"):
        if section in config:
            result[section] = {**config[section], "api_key": _mask_api_key(config[section].get("api_key", ""))}
    return result


@router.get("/llm-config")
async def get_llm_config(user: User = Depends(get_current_user)) -> dict:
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
    config = row["llm_config"] if isinstance(row["llm_config"], dict) else json.loads(row["llm_config"])
    return _mask_llm_config(config)


@router.put("/llm-config")
async def put_llm_config(
    body: LLMConfig,
    user: User = Depends(get_current_user),
) -> dict:
    """Set or update the user's default LLM config.

    Both extraction.api_key and embedding.api_key must be non-empty — there is
    no partial-update semantic. The UI must always send the full key when saving.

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
async def delete_llm_config(user: User = Depends(get_current_user)) -> None:
    """Remove the user's default LLM config.

    Args:
        user: Authenticated user from JWT.
    """
    await execute(
        "DELETE FROM mnemosine_mgmt.user_llm_config WHERE user_id = $1", str(user.id)
    )
```

- [ ] **Step 4: Run tests**

```bash
uv run pytest tests/unit/test_me.py -v
```

Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add mnemosine/api/routers/me.py tests/unit/test_me.py
git commit -m "feat(auth): add /me/llm-config endpoints with API key masking"
```

---

## Task 7: Update Graphs Router for JWT (Scoping + Limits + LLM Inheritance)

**Files:**
- Modify: `mnemosine/api/routers/graphs.py`
- Create: `tests/unit/test_graphs_user.py`

- [ ] **Step 1: Write failing tests**

Create `tests/unit/test_graphs_user.py`:

```python
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from mnemosine.api.main import app


def _make_user(user_id: str = "00000000-0000-0000-0000-000000000001") -> object:
    from mnemosine.models.user import User
    u = User()
    u.id = uuid.UUID(user_id)
    u.email = "test@example.com"
    u.is_active = True
    return u


@pytest.mark.asyncio
async def test_list_graphs_with_jwt_scoped_to_owner() -> None:
    """GET /graphs with JWT returns only graphs owned by the authenticated user."""
    user = _make_user()
    user_id = str(user.id)

    with (
        patch("mnemosine.api.deps.current_active_user", return_value=user),
        patch("mnemosine.db.postgres.fetch_all", AsyncMock(return_value=[
            {"id": "graph-1", "name": "My Graph", "created_at": "2026-01-01"},
        ])) as mock_fetch,
    ):
        client = TestClient(app)
        resp = client.get("/graphs", headers={"Authorization": "Bearer fake-jwt"})
        assert resp.status_code == 200
        # Verify the query filtered by owner_id
        call_args = mock_fetch.call_args[0]
        assert "owner_id" in call_args[0]
        assert call_args[1] == user_id


@pytest.mark.asyncio
async def test_create_graph_with_jwt_at_limit_returns_429() -> None:
    """POST /graphs with JWT returns 429 when max_graphs limit is reached."""
    user = _make_user()
    user_id = str(user.id)

    with (
        patch("mnemosine.api.deps.current_active_user", return_value=user),
        patch("mnemosine.db.postgres.fetch_one", AsyncMock(return_value={
            "max_graphs": 3,
            "max_api_keys": 5,
            "max_ingestion_jobs_per_month": 50,
        })),
        patch("mnemosine.db.postgres.fetch_all", AsyncMock(return_value=[
            {"id": f"g{i}"} for i in range(3)  # 3 graphs = at limit
        ])),
    ):
        client = TestClient(app)
        resp = client.post(
            "/graphs",
            json={"name": "new-graph", "llm_config": {
                "extraction": {"provider": "openai", "base_url": "https://api.openai.com/v1", "model": "gpt-4o-mini", "api_key": "sk-x"},
                "embedding": {"provider": "openai", "base_url": "https://api.openai.com/v1", "model": "text-embedding-3-small", "api_key": "sk-x"},
            }},
            headers={"Authorization": "Bearer fake-jwt"},
        )
        assert resp.status_code == 429
        assert resp.json()["detail"]["limit"] == "max_graphs"


@pytest.mark.asyncio
async def test_create_graph_with_jwt_inherits_llm_config() -> None:
    """POST /graphs with JWT and no llm_config inherits user's default LLM config."""
    import json
    user = _make_user()
    user_default_config = {
        "extraction": {"provider": "openai", "base_url": "https://api.openai.com/v1", "model": "gpt-4o-mini", "api_key": "sk-default"},
        "embedding": {"provider": "openai", "base_url": "https://api.openai.com/v1", "model": "text-embedding-3-small", "api_key": "sk-default"},
    }

    execute_mock = AsyncMock()
    with (
        patch("mnemosine.api.deps.current_active_user", return_value=user),
        patch("mnemosine.db.postgres.fetch_one", AsyncMock(return_value={
            "max_graphs": 3, "max_api_keys": 5, "max_ingestion_jobs_per_month": 50,
        })),
        patch("mnemosine.db.postgres.fetch_all", AsyncMock(side_effect=[
            [],  # graphs_used = 0
            [{"llm_config": json.dumps(user_default_config)}],  # user llm_config
        ])),
        patch("mnemosine.db.postgres.execute", execute_mock),
        patch("mnemosine.db.age.create_graph", AsyncMock()),
    ):
        client = TestClient(app)
        resp = client.post(
            "/graphs",
            json={"name": "new-graph"},  # no llm_config
            headers={"Authorization": "Bearer fake-jwt"},
        )
        assert resp.status_code == 201
        # Verify stored config is the user's default
        insert_call = execute_mock.call_args_list[0]
        stored_config = json.loads(insert_call[0][3])
        assert stored_config["extraction"]["api_key"] == "sk-default"
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
uv run pytest tests/unit/test_graphs_user.py -v
```

Expected: FAIL.

- [ ] **Step 3: Update graphs.py**

Replace `mnemosine/api/routers/graphs.py` with:

```python
from __future__ import annotations

import json
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from mnemosine.api.deps import get_current_user, require_permission, validate_master_key
from mnemosine.db.age import create_graph, drop_graph
from mnemosine.db.postgres import execute, fetch_all, fetch_one
from mnemosine.models.graph import LLMConfig
from mnemosine.models.user import User

router = APIRouter(prefix="/graphs", tags=["graphs"])


class CreateGraphRequest(BaseModel):
    name: str
    llm_config: LLMConfig | None = None

    model_config = {
        "json_schema_extra": {
            "example": {
                "name": "medical-kg",
                "llm_config": {
                    "extraction": {
                        "provider": "openai",
                        "base_url": "https://api.openai.com/v1",
                        "model": "gpt-4o-mini",
                        "api_key": "sk-...",
                    },
                    "embedding": {
                        "provider": "openai",
                        "base_url": "https://api.openai.com/v1",
                        "model": "text-embedding-3-small",
                        "api_key": "sk-...",
                    },
                },
            }
        }
    }


async def _get_user_limits(user_id: str) -> dict:
    """Fetch user limits row. Raises 404 if not found."""
    row = await fetch_one(
        "SELECT max_graphs, max_api_keys, max_ingestion_jobs_per_month "
        "FROM mnemosine_mgmt.user_limits WHERE user_id = $1",
        user_id,
    )
    if row is None:
        raise HTTPException(status_code=404, detail="User limits not found")
    return dict(row)


@router.get("")
async def list_graphs(
    x_master_key: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None),
    current_user: User | None = Depends(get_current_user),
) -> list[dict]:
    """List graphs. Master key → all. JWT → owner's only. API key → accessible only."""
    from mnemosine.config import settings

    if x_master_key is not None:
        if x_master_key != settings.master_key:
            raise HTTPException(status_code=401, detail="Invalid master key")
        rows = await fetch_all(
            "SELECT id, name, created_at FROM mnemosine_mgmt.graphs ORDER BY created_at DESC"
        )
        return [dict(r) for r in rows]

    if current_user is not None:
        rows = await fetch_all(
            "SELECT id, name, created_at FROM mnemosine_mgmt.graphs WHERE owner_id = $1 ORDER BY created_at DESC",
            str(current_user.id),
        )
        return [dict(r) for r in rows]

    if x_api_key is not None:
        rows = await fetch_all(
            """
            SELECT DISTINCT g.id, g.name, g.created_at
            FROM mnemosine_mgmt.graphs g
            JOIN mnemosine_mgmt.role_bindings rb ON rb.graph_id = g.id
            WHERE rb.api_key = $1
            ORDER BY g.created_at DESC
            """,
            x_api_key,
        )
        return [dict(r) for r in rows]

    raise HTTPException(status_code=401, detail="Provide X-Master-Key, X-Api-Key, or Bearer token")


@router.post("", status_code=201)
async def create_graph_endpoint(
    body: CreateGraphRequest,
    x_master_key: str | None = Header(default=None),
    current_user: User | None = Depends(get_current_user),
) -> dict:
    """Create a new knowledge graph.

    Args:
        body: Graph name and optional LLM config.
        x_master_key: Optional master key header.
        current_user: Optional JWT user.

    Returns:
        Dict with graph_id.

    Raises:
        HTTPException: 401 if no valid auth. 429 if user graph limit reached.
        HTTPException: 400 if JWT auth and no llm_config and no user default.
    """
    from mnemosine.config import settings

    owner_id: str | None = None

    if x_master_key is not None:
        if x_master_key != settings.master_key:
            raise HTTPException(status_code=401, detail="Invalid master key")
        # Master key: llm_config must be explicit
        if body.llm_config is None:
            raise HTTPException(status_code=400, detail="llm_config is required")
        llm_config = body.llm_config

    elif current_user is not None:
        user_id = str(current_user.id)
        owner_id = user_id

        # Enforce graph limit
        limits = await _get_user_limits(user_id)
        graphs_count = await fetch_all(
            "SELECT id FROM mnemosine_mgmt.graphs WHERE owner_id = $1", user_id
        )
        if len(graphs_count) >= limits["max_graphs"]:
            raise HTTPException(
                status_code=429,
                detail={"error": "limit_exceeded", "limit": "max_graphs", "max": limits["max_graphs"]},
            )

        # Resolve llm_config: explicit > user default > error
        if body.llm_config is not None:
            llm_config = body.llm_config
        else:
            default_rows = await fetch_all(
                "SELECT llm_config FROM mnemosine_mgmt.user_llm_config WHERE user_id = $1", user_id
            )
            if not default_rows:
                raise HTTPException(
                    status_code=400,
                    detail={
                        "error": "llm_config_required",
                        "message": "Set a default LLM config via PUT /me/llm-config or provide llm_config in the request body.",
                    },
                )
            raw = default_rows[0]["llm_config"]
            config_dict = raw if isinstance(raw, dict) else json.loads(raw)
            llm_config = LLMConfig(**config_dict)

    else:
        raise HTTPException(status_code=401, detail="Provide X-Master-Key or Bearer token")

    graph_id = str(uuid.uuid4())
    await execute(
        "INSERT INTO mnemosine_mgmt.graphs (id, name, llm_config, owner_id) VALUES ($1, $2, $3, $4)",
        graph_id,
        body.name,
        json.dumps(llm_config.model_dump()),
        owner_id,
    )
    await create_graph(graph_id)
    return {"graph_id": graph_id}


@router.get("/{graph_id}", dependencies=[Depends(require_permission("read"))])
async def get_graph(graph_id: str) -> dict:
    """Get graph metadata. Requires read permission."""
    row = await fetch_one(
        "SELECT id, name, created_at FROM mnemosine_mgmt.graphs WHERE id=$1", graph_id
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Graph not found")
    return dict(row)


@router.delete("/{graph_id}", status_code=204)
async def delete_graph(
    graph_id: str,
    x_master_key: str | None = Header(default=None),
    current_user: User | None = Depends(get_current_user),
) -> None:
    """Delete a graph. Master key deletes any graph. JWT deletes own graphs only.

    Args:
        graph_id: UUID of the graph to delete.
        x_master_key: Optional master key.
        current_user: Optional JWT user.

    Raises:
        HTTPException: 401 if no valid auth. 403 if JWT user doesn't own the graph.
    """
    from mnemosine.config import settings

    if x_master_key is not None:
        if x_master_key != settings.master_key:
            raise HTTPException(status_code=401, detail="Invalid master key")
    elif current_user is not None:
        row = await fetch_one(
            "SELECT owner_id FROM mnemosine_mgmt.graphs WHERE id = $1", graph_id
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Graph not found")
        if str(row["owner_id"]) != str(current_user.id):
            raise HTTPException(status_code=403, detail="You do not own this graph")
    else:
        raise HTTPException(status_code=401, detail="Provide X-Master-Key or Bearer token")

    await drop_graph(graph_id)
    await execute("DELETE FROM mnemosine_mgmt.graphs WHERE id=$1", graph_id)
```

- [ ] **Step 4: Run tests**

```bash
uv run pytest tests/unit/test_graphs_user.py -v
```

Expected: all PASS.

- [ ] **Step 5: Run full test suite**

```bash
task test
```

Expected: all existing tests still pass.

- [ ] **Step 6: Commit**

```bash
git add mnemosine/api/routers/graphs.py tests/unit/test_graphs_user.py
git commit -m "feat(auth): update graphs router for JWT scoping, limits, and LLM inheritance"
```

---

## Task 8: Update api_keys Router for JWT (Scoping + Limits)

**Files:**
- Modify: `mnemosine/api/routers/api_keys.py`
- Create: `tests/unit/test_api_keys_user.py`

- [ ] **Step 1: Write failing tests**

Create `tests/unit/test_api_keys_user.py`:

```python
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from mnemosine.api.main import app


def _make_user(user_id: str = "00000000-0000-0000-0000-000000000001"):
    from mnemosine.models.user import User
    u = User()
    u.id = uuid.UUID(user_id)
    u.email = "test@example.com"
    u.is_active = True
    return u


@pytest.mark.asyncio
async def test_list_api_keys_with_jwt_returns_only_owned() -> None:
    """GET /api-keys with JWT returns only keys owned by the user."""
    user = _make_user()
    with (
        patch("mnemosine.api.deps.current_active_user", return_value=user),
        patch("mnemosine.db.postgres.fetch_all", AsyncMock(return_value=[
            {"key": "k1", "name": "my-key", "created_at": "2026-01-01"},
        ])) as mock_fetch,
    ):
        client = TestClient(app)
        resp = client.get("/api-keys", headers={"Authorization": "Bearer fake-jwt"})
        assert resp.status_code == 200
        assert len(resp.json()) == 1
        call_args = mock_fetch.call_args[0]
        assert "owner_id" in call_args[0]


@pytest.mark.asyncio
async def test_create_api_key_at_limit_returns_429() -> None:
    """POST /api-keys returns 429 when max_api_keys limit is reached."""
    user = _make_user()
    with (
        patch("mnemosine.api.deps.current_active_user", return_value=user),
        patch("mnemosine.db.postgres.fetch_one", AsyncMock(return_value={
            "max_graphs": 3, "max_api_keys": 5, "max_ingestion_jobs_per_month": 50,
        })),
        patch("mnemosine.db.postgres.fetch_all", AsyncMock(return_value=[
            {"key": f"k{i}"} for i in range(5)  # at limit
        ])),
    ):
        client = TestClient(app)
        resp = client.post(
            "/api-keys",
            json={"name": "new-key"},
            headers={"Authorization": "Bearer fake-jwt"},
        )
        assert resp.status_code == 429
        assert resp.json()["detail"]["limit"] == "max_api_keys"
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
uv run pytest tests/unit/test_api_keys_user.py -v
```

Expected: FAIL.

- [ ] **Step 3: Update api_keys.py**

Replace `mnemosine/api/routers/api_keys.py` with:

```python
from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from mnemosine.api.deps import get_current_user, validate_master_key
from mnemosine.db.postgres import execute, fetch_all, fetch_one
from mnemosine.models.user import User

router = APIRouter(prefix="/api-keys", tags=["api-keys"])


class CreateApiKeyRequest(BaseModel):
    name: str


async def _get_user_limits(user_id: str) -> dict:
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
    current_user: User | None = Depends(get_current_user),
) -> list[dict]:
    """List API keys. Master key → all keys. JWT → owned keys only."""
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
            "SELECT key, name, created_at FROM mnemosine_mgmt.api_keys WHERE owner_id = $1 ORDER BY created_at DESC",
            str(current_user.id),
        )
        return [dict(r) for r in rows]

    raise HTTPException(status_code=401, detail="Provide X-Master-Key or Bearer token")


@router.post("", status_code=201)
async def create_api_key(
    body: CreateApiKeyRequest,
    x_master_key: str | None = Header(default=None),
    current_user: User | None = Depends(get_current_user),
) -> dict:
    """Create a new API key.

    Args:
        body: Key name.
        x_master_key: Optional master key.
        current_user: Optional JWT user.

    Returns:
        Dict with key and name.

    Raises:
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
                detail={"error": "limit_exceeded", "limit": "max_api_keys", "max": limits["max_api_keys"]},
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
    current_user: User | None = Depends(get_current_user),
) -> None:
    """Revoke an API key. Master key revokes any key. JWT revokes only owned keys.

    Args:
        key: The API key string to revoke.
        x_master_key: Optional master key.
        current_user: Optional JWT user.

    Raises:
        HTTPException: 403 if JWT user doesn't own the key.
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
```

- [ ] **Step 4: Run tests**

```bash
uv run pytest tests/unit/test_api_keys_user.py -v
task test
```

Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add mnemosine/api/routers/api_keys.py tests/unit/test_api_keys_user.py
git commit -m "feat(auth): update api_keys router for JWT scoping and limits"
```

---

## Task 9: Admin UI — JWT Auth in ApiClient and useAuth

**Files:**
- Modify: `admin-ui/src/api/types.ts`
- Modify: `admin-ui/src/api/client.ts`
- Modify: `admin-ui/src/hooks/useAuth.tsx`

- [ ] **Step 1: Add new types to types.ts**

Append to `admin-ui/src/api/types.ts`:

```typescript
export interface LLMProviderConfigMasked {
  provider: string;
  base_url: string;
  model: string;
  api_key: string; // masked in responses
}

export interface LLMConfigMasked {
  extraction: LLMProviderConfigMasked;
  embedding: LLMProviderConfigMasked;
}

export interface UserLimits {
  max_graphs: number;
  graphs_used: number;
  max_api_keys: number;
  api_keys_used: number;
  max_ingestion_jobs_per_month: number;
  ingestion_jobs_this_month: number;
}

export interface UserProfile {
  id: string;
  email: string;
  display_name: string | null;
  avatar_url: string | null;
  tier: string;
  limits: UserLimits;
}
```

- [ ] **Step 2: Add JWT auth type and /me methods to ApiClient**

In `admin-ui/src/api/client.ts`, change `AuthType`:

```typescript
export type AuthType = "api_key" | "master_key" | "jwt";
```

Update `authHeaders()` method:

```typescript
private authHeaders(): Record<string, string> {
  if (this.authType === "master_key") return { "X-Master-Key": this.key };
  if (this.authType === "jwt") return { "Authorization": `Bearer ${this.key}` };
  return { "X-API-Key": this.key };
}
```

Append to the class:

```typescript
// --- User Profile ---

getMe(): Promise<UserProfile> {
  return this.request("/me");
}

getLlmConfig(): Promise<LLMConfigMasked> {
  return this.request("/me/llm-config");
}

putLlmConfig(config: LLMConfig): Promise<LLMConfigMasked> {
  return this.request("/me/llm-config", {
    method: "PUT",
    body: JSON.stringify(config),
  });
}

deleteLlmConfig(): Promise<void> {
  return this.request("/me/llm-config", { method: "DELETE" });
}

deleteMe(): Promise<void> {
  return this.request("/me", { method: "DELETE" });
}
```

Add import at top:
```typescript
import type { ..., UserProfile, LLMConfig, LLMConfigMasked } from "./types";
```

- [ ] **Step 3: Update useAuth.tsx for JWT mode**

Replace `admin-ui/src/hooks/useAuth.tsx` with:

```typescript
import { createContext, useContext, useState, useMemo, useCallback, type ReactNode } from "react";
import { ApiClient, type AuthType } from "../api/client";

interface AuthState {
  apiKey: string | null;
  authType: AuthType;
  client: ApiClient | null;
  login: (key: string, authType: AuthType) => void;
  loginWithJwt: (jwt: string) => void;
  logout: () => void;
  isJwtAuth: boolean;
}

const JWT_STORAGE_KEY = "mnemosine_jwt";
const SESSION_KEY = "apiKey";
const SESSION_AUTH_TYPE = "authType";

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  // JWT auth (persistent, localStorage)
  const [jwt, setJwt] = useState<string | null>(
    () => localStorage.getItem(JWT_STORAGE_KEY),
  );

  // Legacy api_key / master_key auth (session, sessionStorage)
  const [apiKey, setApiKey] = useState<string | null>(
    () => sessionStorage.getItem(SESSION_KEY),
  );
  const [authType, setAuthType] = useState<AuthType>(
    () => (sessionStorage.getItem(SESSION_AUTH_TYPE) as AuthType) ?? "api_key",
  );

  // Active key and type: JWT takes priority over legacy
  const activeKey = jwt ?? apiKey;
  const activeAuthType: AuthType = jwt ? "jwt" : authType;

  const client = useMemo(
    () => (activeKey ? new ApiClient(activeKey, activeAuthType) : null),
    [activeKey, activeAuthType],
  );

  const loginWithJwt = useCallback((token: string) => {
    localStorage.setItem(JWT_STORAGE_KEY, token);
    setJwt(token);
  }, []);

  const login = useCallback((key: string, type: AuthType) => {
    sessionStorage.setItem(SESSION_KEY, key);
    sessionStorage.setItem(SESSION_AUTH_TYPE, type);
    setApiKey(key);
    setAuthType(type);
  }, []);

  const logout = useCallback(() => {
    localStorage.removeItem(JWT_STORAGE_KEY);
    sessionStorage.removeItem(SESSION_KEY);
    sessionStorage.removeItem(SESSION_AUTH_TYPE);
    setJwt(null);
    setApiKey(null);
    setAuthType("api_key");
  }, []);

  return (
    <AuthContext.Provider value={{
      apiKey: activeKey,
      authType: activeAuthType,
      client,
      login,
      loginWithJwt,
      logout,
      isJwtAuth: jwt !== null,
    }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
```

- [ ] **Step 4: Run Admin UI tests**

```bash
cd admin-ui && npm test -- --run
```

Expected: existing tests pass (no regressions).

- [ ] **Step 5: Commit**

```bash
git add admin-ui/src/api/types.ts admin-ui/src/api/client.ts admin-ui/src/hooks/useAuth.tsx
git commit -m "feat(admin-ui): add JWT auth type and /me API client methods"
```

---

## Task 10: Admin UI — Login Page + OAuth Callback

**Files:**
- Modify: `admin-ui/src/pages/LoginPage.tsx`
- Modify: `admin-ui/src/App.tsx`

- [ ] **Step 1: Update LoginPage.tsx to show OAuth buttons**

Replace content of `admin-ui/src/pages/LoginPage.tsx` with:

```tsx
import { useState } from "react";
import { Button, Card, Divider, Input, Space, Typography } from "antd";
import { GithubOutlined, GoogleOutlined } from "@ant-design/icons";
import type { AuthType } from "../api/client";

const { Title, Text } = Typography;

interface Props {
  onLogin: (key: string, authType: AuthType) => void;
}

export default function LoginPage({ onLogin }: Props) {
  const [legacyKey, setLegacyKey] = useState("");
  const [legacyType, setLegacyType] = useState<AuthType>("master_key");

  const handleOAuth = (provider: "google" | "github") => {
    // Redirect to FastAPI-Users authorize endpoint.
    // The backend will complete the OAuth flow and redirect to /auth/{provider}/wrap,
    // which wraps the JWT in a short-lived OTP and redirects to /admin/auth/callback?otp=...
    // The SPA then exchanges the OTP for a JWT via POST /auth/token.
    window.location.href = `/auth/${provider}/authorize`;
  };

  return (
    <div style={{ display: "flex", justifyContent: "center", alignItems: "center", minHeight: "100vh", background: "#0a0a0f" }}>
      <Card style={{ width: 400, background: "#111827", border: "1px solid #1f2937" }}>
        <Space direction="vertical" size="large" style={{ width: "100%" }}>
          <Title level={3} style={{ color: "#fff", textAlign: "center", margin: 0 }}>
            Mnemosine
          </Title>

          <Space direction="vertical" size="middle" style={{ width: "100%" }}>
            <Button
              size="large"
              icon={<GoogleOutlined />}
              block
              onClick={() => handleOAuth("google")}
              style={{ background: "#1f2937", color: "#fff", border: "1px solid #374151" }}
            >
              Continua con Google
            </Button>
            <Button
              size="large"
              icon={<GithubOutlined />}
              block
              onClick={() => handleOAuth("github")}
              style={{ background: "#1f2937", color: "#fff", border: "1px solid #374151" }}
            >
              Continua con GitHub
            </Button>
          </Space>

          <Divider style={{ color: "#4b5563", borderColor: "#1f2937" }}>
            <Text style={{ color: "#6b7280", fontSize: 12 }}>oppure accedi con chiave</Text>
          </Divider>

          <Space.Compact style={{ width: "100%" }}>
            <Button
              style={{ width: 110, background: legacyType === "master_key" ? "#0d5e5e" : "#1f2937", color: "#fff", border: "1px solid #374151" }}
              onClick={() => setLegacyType("master_key")}
            >
              Master Key
            </Button>
            <Button
              style={{ width: 110, background: legacyType === "api_key" ? "#0d5e5e" : "#1f2937", color: "#fff", border: "1px solid #374151" }}
              onClick={() => setLegacyType("api_key")}
            >
              API Key
            </Button>
          </Space.Compact>
          <Space.Compact style={{ width: "100%" }}>
            <Input.Password
              placeholder={legacyType === "master_key" ? "Master key..." : "API key..."}
              value={legacyKey}
              onChange={(e) => setLegacyKey(e.target.value)}
              onPressEnter={() => legacyKey && onLogin(legacyKey, legacyType)}
              style={{ background: "#1f2937", color: "#fff", border: "1px solid #374151" }}
            />
            <Button
              type="primary"
              onClick={() => legacyKey && onLogin(legacyKey, legacyType)}
              disabled={!legacyKey}
            >
              Accedi
            </Button>
          </Space.Compact>
        </Space>
      </Card>
    </div>
  );
}
```

- [ ] **Step 2: Add OAuth callback route to App.tsx**

In `App.tsx`, add `OAuthCallbackPage` component and route. Import `loginWithJwt` from `useAuth`.

**Route path note:** The Admin UI is served at `/admin/` with `<BrowserRouter basename="/admin">`. React Router routes are relative to this base, so `<Route path="/auth/callback">` matches the URL `/admin/auth/callback`. The backend wrap endpoints redirect to `/admin/auth/callback?otp=...` — this is consistent. Do not add `/admin` prefix to the React Router path.

Add this component before `AppContent`. It reads the `?otp=` param and exchanges it for a JWT via `POST /auth/token` — the JWT never appears in the browser URL:

```tsx
function OAuthCallbackPage() {
  const { loginWithJwt } = useAuth();
  const navigate = useNavigate();

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const otp = params.get("otp");
    if (!otp) {
      navigate("/", { replace: true });
      return;
    }
    // Exchange OTP for JWT — OTP is single-use and expires in 30s
    fetch("/auth/token", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ otp }),
    })
      .then((r) => r.json())
      .then((data) => {
        if (data.access_token) {
          loginWithJwt(data.access_token);
          navigate("/overview", { replace: true });
        } else {
          navigate("/?error=auth_failed", { replace: true });
        }
      })
      .catch(() => navigate("/?error=auth_failed", { replace: true }));
  }, [loginWithJwt, navigate]);

  return <div style={{ color: "#fff", padding: 48, textAlign: "center" }}>Accesso in corso...</div>;
}
```

In `AppContent`, update the auth check and add the callback route:

```tsx
// Replace:  if (!apiKey) { return <LoginPage onLogin={login} />; }
// With the route-based approach — move LoginPage into Routes:

// Inside <Routes>, add before the catch-all:
<Route path="/auth/callback" element={<OAuthCallbackPage />} />
```

And wrap the existing routes in a check:
```tsx
if (!apiKey) {
  return (
    <Routes>
      <Route path="/auth/callback" element={<OAuthCallbackPage />} />
      <Route path="*" element={<LoginPage onLogin={login} />} />
    </Routes>
  );
}
```

- [ ] **Step 3: Verify app builds**

```bash
cd admin-ui && npm run build
```

Expected: no TypeScript errors, build succeeds.

- [ ] **Step 4: Commit**

```bash
git add admin-ui/src/pages/LoginPage.tsx admin-ui/src/App.tsx
git commit -m "feat(admin-ui): replace login with OAuth buttons, add callback handler"
```

---

## Task 11: Admin UI — /me Page (Profile, Limits, BYOK Form)

**Files:**
- Create: `admin-ui/src/pages/MePage.tsx`
- Modify: `admin-ui/src/App.tsx` (add /me route)
- Modify: `admin-ui/src/components/layout/AppLayout.tsx` or Navbar (add user avatar + menu)

- [ ] **Step 1: Create MePage.tsx**

Create `admin-ui/src/pages/MePage.tsx`:

```tsx
import { useEffect, useState } from "react";
import { Avatar, Button, Card, Col, Form, Input, Progress, Row, Space, Tag, Typography, Divider, Popconfirm, message } from "antd";
import { UserOutlined } from "@ant-design/icons";
import { useAuth } from "../hooks/useAuth";
import type { UserProfile, LLMConfig, LLMConfigMasked } from "../api/types";

const { Title, Text } = Typography;

export default function MePage() {
  const { client, logout } = useAuth();
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [llmConfig, setLlmConfig] = useState<LLMConfigMasked | null>(null);
  const [llmForm] = Form.useForm();
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!client) return;
    Promise.all([
      client.getMe(),
      client.getLlmConfig().catch(() => null),
    ]).then(([p, l]) => {
      setProfile(p);
      setLlmConfig(l);
      if (l) {
        llmForm.setFieldsValue({
          extraction_provider: l.extraction.provider,
          extraction_base_url: l.extraction.base_url,
          extraction_model: l.extraction.model,
          embedding_provider: l.embedding.provider,
          embedding_base_url: l.embedding.base_url,
          embedding_model: l.embedding.model,
        });
      }
    }).finally(() => setLoading(false));
  }, [client, llmForm]);

  const handleSaveLlm = async (values: Record<string, string>) => {
    if (!client) return;
    const config: LLMConfig = {
      extraction: {
        provider: values.extraction_provider,
        base_url: values.extraction_base_url,
        model: values.extraction_model,
        api_key: values.extraction_api_key,
      },
      embedding: {
        provider: values.embedding_provider,
        base_url: values.embedding_base_url,
        model: values.embedding_model,
        api_key: values.embedding_api_key,
      },
    };
    const saved = await client.putLlmConfig(config);
    setLlmConfig(saved);
    message.success("LLM config salvata");
  };

  const handleDeleteAccount = async () => {
    if (!client) return;
    await client.deleteMe();
    message.info("Account in fase di eliminazione");
    logout();
  };

  if (loading || !profile) return null;

  const { limits } = profile;

  return (
    <div style={{ padding: 24, maxWidth: 700, margin: "0 auto" }}>
      <Space direction="vertical" size="large" style={{ width: "100%" }}>

        {/* Profile */}
        <Card>
          <Space align="center" size="middle">
            <Avatar size={64} src={profile.avatar_url} icon={<UserOutlined />} />
            <div>
              <Title level={4} style={{ margin: 0 }}>{profile.display_name ?? profile.email}</Title>
              <Text type="secondary">{profile.email}</Text>
              <div><Tag color="blue" style={{ marginTop: 4 }}>{profile.tier.toUpperCase()}</Tag></div>
            </div>
          </Space>
        </Card>

        {/* Limits */}
        <Card title="Utilizzo">
          <Row gutter={[16, 16]}>
            <Col span={24}>
              <Text>Graph ({limits.graphs_used} / {limits.max_graphs})</Text>
              <Progress percent={Math.round((limits.graphs_used / limits.max_graphs) * 100)} size="small" />
            </Col>
            <Col span={24}>
              <Text>API Key ({limits.api_keys_used} / {limits.max_api_keys})</Text>
              <Progress percent={Math.round((limits.api_keys_used / limits.max_api_keys) * 100)} size="small" />
            </Col>
            <Col span={24}>
              <Text>Ingestion job questo mese ({limits.ingestion_jobs_this_month} / {limits.max_ingestion_jobs_per_month})</Text>
              <Progress percent={Math.round((limits.ingestion_jobs_this_month / limits.max_ingestion_jobs_per_month) * 100)} size="small" />
            </Col>
          </Row>
        </Card>

        {/* BYOK LLM Config */}
        <Card title="LLM Provider (BYOK)">
          <Text type="secondary" style={{ display: "block", marginBottom: 16 }}>
            Questa configurazione viene usata automaticamente quando crei un nuovo graph.
            Puoi sovrascriverla per singolo graph.
          </Text>
          <Form form={llmForm} layout="vertical" onFinish={handleSaveLlm}>
            <Divider orientation="left">Extraction</Divider>
            <Row gutter={12}>
              <Col span={8}><Form.Item name="extraction_provider" label="Provider"><Input placeholder="openai" /></Form.Item></Col>
              <Col span={16}><Form.Item name="extraction_base_url" label="Base URL"><Input placeholder="https://api.openai.com/v1" /></Form.Item></Col>
            </Row>
            <Row gutter={12}>
              <Col span={12}><Form.Item name="extraction_model" label="Model"><Input placeholder="gpt-4o-mini" /></Form.Item></Col>
              <Col span={12}><Form.Item name="extraction_api_key" label="API Key"><Input.Password placeholder={llmConfig ? "Lascia vuoto per mantenere" : "sk-..."} /></Form.Item></Col>
            </Row>

            <Divider orientation="left">Embedding</Divider>
            <Row gutter={12}>
              <Col span={8}><Form.Item name="embedding_provider" label="Provider"><Input placeholder="openai" /></Form.Item></Col>
              <Col span={16}><Form.Item name="embedding_base_url" label="Base URL"><Input placeholder="https://api.openai.com/v1" /></Form.Item></Col>
            </Row>
            <Row gutter={12}>
              <Col span={12}><Form.Item name="embedding_model" label="Model"><Input placeholder="text-embedding-3-small" /></Form.Item></Col>
              <Col span={12}><Form.Item name="embedding_api_key" label="API Key"><Input.Password placeholder={llmConfig ? "Lascia vuoto per mantenere" : "sk-..."} /></Form.Item></Col>
            </Row>

            <Button type="primary" htmlType="submit">Salva</Button>
          </Form>
        </Card>

        {/* Danger zone */}
        <Card title="Zona pericolosa" style={{ borderColor: "#991b1b" }}>
          <Popconfirm
            title="Eliminare l'account?"
            description="Tutti i graph e le API key saranno eliminati definitivamente."
            onConfirm={handleDeleteAccount}
            okText="Sì, elimina"
            cancelText="Annulla"
            okButtonProps={{ danger: true }}
          >
            <Button danger>Elimina account</Button>
          </Popconfirm>
        </Card>
      </Space>
    </div>
  );
}
```

- [ ] **Step 2: Add /me route and user menu to App.tsx**

In `App.tsx`:
1. Import `MePage` and add route `/me` to the authenticated routes (outside isMaster check).
2. Pass `isJwtAuth` to `AppLayout` so it can show the user avatar.

Add to imports:
```tsx
import MePage from "./pages/MePage";
```

Inside authenticated `<Routes>`:
```tsx
<Route path="/me" element={<MePage />} />
```

- [ ] **Step 3: Add user avatar to Navbar/AppLayout**

Find the `AppLayout` component (likely `admin-ui/src/components/layout/AppLayout.tsx`). Add a user avatar button that links to `/me` and a logout action when `isJwtAuth` is true.

Read the file first, then add:
```tsx
import { useNavigate } from "react-router-dom";
import { useAuth } from "../../hooks/useAuth";

// Inside the layout header area:
const { isJwtAuth, logout } = useAuth();
const navigate = useNavigate();

// Add a user menu button at the top-right of the header:
{isJwtAuth && (
  <Dropdown menu={{ items: [
    { key: "me", label: "Account", onClick: () => navigate("/me") },
    { key: "logout", label: "Logout", danger: true, onClick: logout },
  ]}}>
    <Avatar icon={<UserOutlined />} style={{ cursor: "pointer" }} />
  </Dropdown>
)}
```

- [ ] **Step 4: Build and verify**

```bash
cd admin-ui && npm run build
```

Expected: no errors.

- [ ] **Step 5: Run all tests**

```bash
task test
cd admin-ui && npm test -- --run
```

Expected: all pass.

- [ ] **Step 6: Commit**

```bash
git add admin-ui/src/pages/MePage.tsx admin-ui/src/App.tsx admin-ui/src/components/
git commit -m "feat(admin-ui): add /me page with profile, limits dashboard, and BYOK LLM form"
```

---

## Final Verification

- [ ] **Run full backend test suite**

```bash
task test
```

- [ ] **Run lint and type check**

```bash
task lint
```

- [ ] **Manual smoke test (requires docker-compose up)**

```bash
task dev
```

1. Open http://localhost:8000/docs — verify `/auth/google/authorize`, `/me`, `/me/llm-config` endpoints are listed.
2. Open http://localhost:8000/admin — verify login page shows OAuth buttons.
3. Use `X-Master-Key` to create a graph via Swagger — verify it still works.

- [ ] **Final commit if any fixes needed**

```bash
git add -p
git commit -m "fix(auth): post-integration smoke test fixes"
```
