from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path

import structlog
from fastapi import FastAPI
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from mnemosine.api.routers import (
    api_keys,
    auth,
    graphs,
    info,
    ingest,
    me,
    ontology,
    query,
    role_bindings,
    stats,
)
from mnemosine.config import settings
from mnemosine.db.postgres import close_pool, get_pool
from mnemosine.db.user_db import (
    auth_backend,
    engine,
    fastapi_users,
    github_oauth_client,
    google_oauth_client,
)

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Manage asyncpg pool and SQLAlchemy engine lifecycle."""
    await get_pool()
    async with engine.begin() as _conn:
        # Validate SQLAlchemy connection (DDL is managed by migrations)
        pass
    logger.info("app.started")
    yield
    await close_pool()
    await engine.dispose()
    logger.info("app.stopped")


app = FastAPI(title="Mnemosine", version="0.1.0", lifespan=lifespan)

app.include_router(graphs.router)
app.include_router(ontology.router)
app.include_router(ingest.router)
app.include_router(query.router)
app.include_router(api_keys.router)
app.include_router(role_bindings.router)
app.include_router(info.router)
app.include_router(stats.router)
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


@app.get("/")
async def root_redirect() -> RedirectResponse:
    """Redirect root to admin UI."""
    return RedirectResponse(url="/admin")


@app.get("/health")
async def health() -> dict[str, str]:
    """Liveness check."""
    return {"status": "ok"}


@app.get("/ready")
async def ready() -> dict[str, str]:
    """Readiness check — verifies DB connectivity."""
    from fastapi import HTTPException

    try:
        pool = await get_pool()
        await pool.fetchval("SELECT 1")
        return {"status": "ok"}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


# Serve admin UI static files
_admin_dist = Path(__file__).resolve().parent.parent.parent / "admin-ui" / "dist"

if _admin_dist.is_dir():
    app.mount("/admin/assets", StaticFiles(directory=_admin_dist / "assets"), name="admin-assets")

    @app.get("/admin/{full_path:path}")
    async def admin_spa(full_path: str) -> FileResponse:
        """Serve the admin SPA; fall back to index.html for client-side routing."""
        file = _admin_dist / full_path
        if file.is_file():
            return FileResponse(file)
        return FileResponse(_admin_dist / "index.html")

    @app.get("/admin")
    async def admin_root() -> FileResponse:
        """Serve admin UI root."""
        return FileResponse(_admin_dist / "index.html")
