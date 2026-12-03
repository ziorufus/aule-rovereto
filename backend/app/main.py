import asyncio
import contextlib
import fcntl
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from starlette.middleware.sessions import SessionMiddleware

from . import auth
from .config import BACKEND_DIR, get_settings
from .routers import admin, public
from .sync import SyncWorker

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
settings = get_settings()


def run_migrations() -> None:
    """Applica le migrazioni Alembic; il lock evita che più worker lo facciano insieme."""
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    fd = os.open(f"{settings.lock_file}.migrate", os.O_RDWR | os.O_CREAT, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        command.upgrade(cfg, "head")
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await asyncio.to_thread(run_migrations)
    task = asyncio.create_task(SyncWorker(settings).run()) if settings.sync_enabled else None
    yield
    if task:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="Aule", lifespan=lifespan)
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.secret_key,
    session_cookie="aule_session",
    max_age=7 * 24 * 3600,
    same_site="lax",
    https_only=settings.secure_cookies,
)
app.include_router(auth.router)
app.include_router(public.router)
app.include_router(admin.router)


# --- Build del frontend (opzionale): stesso dominio, fallback SPA --------------------
dist = Path(settings.frontend_dist)
if (dist / "index.html").is_file():
    dist_root = dist.resolve()

    # HEAD serve ai client che verificano l'URL prima di caricarlo (es. Anthias):
    # con il solo GET ricevono 405 e scartano la pagina.
    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/") or path == "api":
            raise HTTPException(404)
        candidate = (dist_root / path).resolve()
        if path and candidate.is_file() and candidate.is_relative_to(dist_root):
            return FileResponse(candidate)
        return FileResponse(dist_root / "index.html", headers={"Cache-Control": "no-cache"})
