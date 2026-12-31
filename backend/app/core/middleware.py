"""Gives every request an ID and writes one log line about it."""

import time
import uuid

import structlog
from starlette.datastructures import MutableHeaders
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

HEADER = "X-Request-ID"

log = structlog.get_logger(__name__)


class RequestIdMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Always our own ID: one supplied by a client could be forged or repeated.
        request_id = uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        # Not cleared afterwards, because the server logs a crash after we return.
        # Each request runs in its own context, so IDs cannot mix.
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)

        status: int | None = None
        start = time.perf_counter()

        async def send_with_id(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)[HEADER] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        except Exception:
            status = 500
            raise
        finally:
            log.info(
                "request",
                method=scope["method"],
                path=scope["path"],  # without the query string, which can hold tokens
                status=status,
                duration_ms=round((time.perf_counter() - start) * 1000, 1),
            )


async def handle_crash(request: Request, error: Exception) -> JSONResponse:
    """Build the 500 response. It is sent outside the middleware, so it adds the ID itself."""
    request_id: str = request.state.request_id
    return JSONResponse(
        {
            "error": {
                "code": "internal_error",
                "message": "Something went wrong. Quote the request ID when reporting this.",
                "request_id": request_id,
            }
        },
        status_code=500,
        headers={HEADER: request_id},
    )
