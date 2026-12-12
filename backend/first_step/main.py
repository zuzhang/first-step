import os

from fastapi import APIRouter, FastAPI

from . import __version__
from .db import check_database

router = APIRouter(prefix="/api")


@router.get("/health")
def health() -> dict:
    db_ok = check_database()
    return {
        "status": "ok" if db_ok else "degraded",
        "database": "ok" if db_ok else "error",
        "version": __version__,
    }


def create_app() -> FastAPI:
    app = FastAPI(
        title="First Step",
        version=__version__,
        openapi_url="/api/openapi.json",
        docs_url="/api/docs",
        redoc_url=None,
    )
    app.include_router(router)
    return app


app = create_app()


def run() -> None:
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("FIRST_STEP_API_PORT", "8710")))


if __name__ == "__main__":
    run()
