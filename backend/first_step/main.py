import logging
import os
import sqlite3
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI

from . import __version__, chat, plans, prep, slots, tasks
from .ai import get_ai_client
from .db import check_database, connect, migrate

logger = logging.getLogger("first_step")

router = APIRouter(prefix="/api")
router.include_router(tasks.router)
router.include_router(chat.router)
router.include_router(prep.router)
router.include_router(slots.router)
router.include_router(plans.router)


@router.get("/health")
def health() -> dict:
    db_ok = check_database()
    return {
        "status": "ok" if db_ok else "degraded",
        "database": "ok" if db_ok else "error",
        "version": __version__,
    }


@asynccontextmanager
async def lifespan(app: FastAPI):
    get_ai_client()  # fail fast on an unsupported FIRST_STEP_AI_PROVIDER
    try:
        conn = connect()
        try:
            migrate(conn)
        finally:
            conn.close()
    except sqlite3.Error:
        # Keep serving so /api/health can report the degraded database.
        logger.exception("Database migration failed")
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="First Step",
        version=__version__,
        openapi_url="/api/openapi.json",
        docs_url="/api/docs",
        redoc_url=None,
        lifespan=lifespan,
    )
    app.include_router(router)
    return app


app = create_app()


def run() -> None:
    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(name)s - %(message)s")
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("FIRST_STEP_API_PORT", "8710")))


if __name__ == "__main__":
    run()
