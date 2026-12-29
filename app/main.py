from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.db.migrations import init_database, seed_demo_database
from app.deps import db_manager, profile_store
from app.routers import (
    applications,
    companions,
    exports,
    profile,
    settings as settings_router,
    tailor,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.private_dir.mkdir(parents=True, exist_ok=True)
    init_database(db_manager, "private")
    seed_demo_database(db_manager, profile_store, settings, force=False)
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="CV & Application Tailor", lifespan=lifespan)
    app.mount("/static", StaticFiles(directory=str(settings.static_dir)), name="static")

    app.include_router(applications.router)
    app.include_router(tailor.router)
    app.include_router(companions.router)
    app.include_router(exports.router)
    app.include_router(profile.router)
    app.include_router(settings_router.router)

    @app.get("/", include_in_schema=False)
    def root_redirect():
        return RedirectResponse("/applications", status_code=302)

    @app.get("/health", include_in_schema=False)
    def health():
        return {"status": "ok"}

    return app


app = create_app()
