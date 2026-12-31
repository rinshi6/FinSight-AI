"""One format for every error: {"error": {"code", "message", "request_id"}}.

The response says what the caller can act on. The reason goes to the log, under the same
request ID, because it can name hosts, users or queries.
"""

from http import HTTPStatus

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import DBAPIError, OperationalError, ProgrammingError
from starlette.exceptions import HTTPException

from app.core.middleware import HEADER

UNDEFINED_TABLE = "42P01"  # PostgreSQL's code for a table that does not exist

log = structlog.get_logger(__name__)


class ErrorDetail(BaseModel):
    code: str
    message: str
    request_id: str


class ErrorResponse(BaseModel):
    error: ErrorDetail


class ApiError(Exception):
    """Raise this in a route to send an error with its own code."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def add_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    def own(request: Request, error: ApiError) -> JSONResponse:
        return _respond(request, error.status, error.code, error.message)

    @app.exception_handler(HTTPException)
    def http(request: Request, error: HTTPException) -> JSONResponse:
        """An unknown address or a wrong method, found before any route runs."""
        code = HTTPStatus(error.status_code).phrase.lower().replace(" ", "_")
        response = _respond(request, error.status_code, code, f"{error.detail}.")
        response.headers.update(error.headers or {})
        return response

    @app.exception_handler(RequestValidationError)
    def invalid(request: Request, error: RequestValidationError) -> JSONResponse:
        # Without the rejected value, which could be a secret in the wrong place.
        problems = [
            f"{'.'.join(map(str, problem['loc'][1:])) or 'body'}: {problem['msg']}"
            for problem in error.errors()
        ]
        return _respond(request, 422, "invalid_request", "; ".join(problems))

    @app.exception_handler(OperationalError)
    def unreachable(request: Request, error: OperationalError) -> JSONResponse:
        return _database_unavailable(request, error)

    @app.exception_handler(ProgrammingError)
    def not_set_up(request: Request, error: ProgrammingError) -> JSONResponse:
        if getattr(error.orig, "sqlstate", None) != UNDEFINED_TABLE:
            raise error  # a mistake in our own SQL, so it is a crash
        return _database_unavailable(request, error)

    @app.exception_handler(Exception)
    def crash(request: Request, _error: Exception) -> JSONResponse:
        """The server logs the traceback after this response is sent."""
        message = "Something went wrong. Quote the request ID when reporting this."
        return _respond(request, 500, "internal_error", message)


def _database_unavailable(request: Request, error: DBAPIError) -> JSONResponse:
    log.warning("database_unavailable", reason=str(error.orig))  # without the query
    message = "The database is not available. Try again later."
    return _respond(request, 503, "database_unavailable", message)


def _respond(request: Request, status: int, code: str, message: str) -> JSONResponse:
    request_id: str = request.state.request_id
    detail = ErrorDetail(code=code, message=message, request_id=request_id)
    # A crash is answered outside the middleware, which would otherwise add the header.
    return JSONResponse(
        ErrorResponse(error=detail).model_dump(), status, headers={HEADER: request_id}
    )
