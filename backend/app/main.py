"""DropAI backend entry point: `uvicorn app.main:app`."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session

# Registering side effects: action executors and agents add themselves to their registries on import.
from .agents import creative, manager, operations, research  # noqa: F401
from .config import settings
from .db import engine, init_db
from .routers import business, core, public
from .security import require_token
from .services import executors  # noqa: F401
from .services.scheduler import ensure_automations, scheduler


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    with Session(engine) as session:
        ensure_automations(session)
    if settings.scheduler_enabled:
        scheduler.start()
    yield
    scheduler.stop()


app = FastAPI(title="DropAI", version="0.1.0", lifespan=lifespan,
              description="Lokales, freigabepflichtiges KI-Dropshipping-System")
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()], allow_credentials=False,
                   allow_methods=["*"], allow_headers=["*"],
                   # The GitHub Pages site calls this backend on localhost; browsers check that first.
                   allow_private_network=True)
app.mount("/media", StaticFiles(directory=str(settings.media_dir)), name="media")
app.include_router(core.router, dependencies=[Depends(require_token)])
app.include_router(business.router, dependencies=[Depends(require_token)])
app.include_router(public.router)


@app.get("/health")
def health() -> dict:
    return {"ok": True}
