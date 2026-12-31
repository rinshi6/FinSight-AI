"""Refuses query parameters that an endpoint does not know.

FastAPI ignores them, so "?year=2009" instead of "?fiscal_year=2009" would quietly return
the full list.
"""

from fastapi import Request

from app.core.errors import ApiError


def refuse_unknown_parameters(request: Request) -> None:
    known = [parameter.alias for parameter in request.scope["route"].dependant.query_params]
    unknown = [name[:50] for name in request.query_params if name not in known]
    if unknown:
        allowed = f"Use: {', '.join(known)}" if known else "This address takes none"
        raise ApiError(
            422, "invalid_request", f"Unknown parameter: {', '.join(unknown[:5])}. {allowed}."
        )
