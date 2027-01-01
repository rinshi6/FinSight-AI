"""Builds the application. Start it with: uv run --directory backend python -m app.main"""

import sys

import uvicorn
from fastapi import Depends, FastAPI

from app.api import calculate, chat, documents, health, search, verify
from app.api.strict import refuse_unknown_parameters
from app.core.database import create_db_engine
from app.core.errors import add_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestIdMiddleware
from app.core.settings import ENV_FILE, Settings, SettingsError, load_settings
from app.llm.gateway import Gateway
from app.llm.prices import UnknownModel
from app.retrieval.rerank import Reranker
from app.retrieval.search import Searcher

CACHE = ENV_FILE.parent / "data" / "cache"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    configure_logging(settings.log_level)

    app = FastAPI(title="FinSight AI", dependencies=[Depends(refuse_unknown_parameters)])
    app.state.engine = create_db_engine(settings)
    app.state.health_engine = create_db_engine(settings, pooled=False)
    app.state.model = Gateway(settings, cache=CACHE) if settings.openai_api_key else None
    app.state.question_budget = settings.question_budget_usd
    app.state.searcher = Searcher(
        app.state.engine, app.state.model, settings.question_budget_usd, Reranker()
    )
    app.add_middleware(RequestIdMiddleware)
    add_error_handlers(app)
    app.include_router(health.router, prefix="/api/v1")
    app.include_router(documents.router, prefix="/api/v1")
    app.include_router(calculate.router, prefix="/api/v1")
    app.include_router(verify.router, prefix="/api/v1")
    app.include_router(search.router, prefix="/api/v1")
    app.include_router(chat.router, prefix="/api/v1")
    return app


def main() -> None:
    try:
        app = create_app()
    except (SettingsError, UnknownModel) as error:
        sys.exit(str(error))
    uvicorn.run(app, host="127.0.0.1", port=8000, log_config=None)


if __name__ == "__main__":
    main()
