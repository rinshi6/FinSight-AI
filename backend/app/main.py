"""Builds the application. Start it with: uv run --directory backend python -m app.main"""

import sys

import uvicorn
from fastapi import Depends, FastAPI

from app.api import calculate, documents, health
from app.api.strict import refuse_unknown_parameters
from app.core.database import create_db_engine
from app.core.errors import add_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestIdMiddleware
from app.core.settings import Settings, SettingsError, load_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    configure_logging(settings.log_level)

    app = FastAPI(title="FinSight AI", dependencies=[Depends(refuse_unknown_parameters)])
    app.state.engine = create_db_engine(settings)
    app.state.health_engine = create_db_engine(settings, pooled=False)
    app.add_middleware(RequestIdMiddleware)
    add_error_handlers(app)
    app.include_router(health.router, prefix="/api/v1")
    app.include_router(documents.router, prefix="/api/v1")
    app.include_router(calculate.router, prefix="/api/v1")
    return app


def main() -> None:
    try:
        settings = load_settings()
    except SettingsError as error:
        sys.exit(str(error))
    uvicorn.run(create_app(settings), host="127.0.0.1", port=8000, log_config=None)


if __name__ == "__main__":
    main()
