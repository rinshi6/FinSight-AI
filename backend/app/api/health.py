"""GET /health: can this service do its job right now?"""

from typing import Literal

import structlog
from fastapi import APIRouter, Request, Response
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from app.core.database import pgvector_available

log = structlog.get_logger(__name__)
router = APIRouter()


class Checks(BaseModel):
    database: Literal["ok", "unavailable"]
    pgvector: Literal["ok", "unavailable", "unknown"]


class Health(BaseModel):
    status: Literal["ok", "unavailable"]
    checks: Checks


@router.get("/health", responses={503: {"model": Health}})
def health(request: Request, response: Response) -> Health:
    # A plain function, so FastAPI runs it in a thread and a slow database blocks nobody else.
    try:
        found = pgvector_available(request.app.state.health_engine)
        checks = Checks(database="ok", pgvector="ok" if found else "unavailable")
    except SQLAlchemyError as error:
        # The reason goes to the log only. It can name the host and user.
        log.warning("health_check_failed", reason=str(getattr(error, "orig", None) or error))
        checks = Checks(database="unavailable", pgvector="unknown")

    if checks.pgvector == "ok":
        return Health(status="ok", checks=checks)
    response.status_code = 503
    return Health(status="unavailable", checks=checks)
