"""RFC 9457 problem+json errors with explicit status semantics."""
from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse


class AppError(Exception):
    status_code = 500
    title = "Internal error"
    error_type = "about:blank"

    def __init__(self, detail: str = "", *, code: str | None = None):
        super().__init__(detail or self.title)
        self.detail = detail or self.title
        self.code = code or self.error_type.rsplit("/", 1)[-1]


class BadRequest(AppError):
    status_code = 400
    title = "Bad request"
    error_type = "https://scgip.local/problems/bad-request"


class Unauthorized(AppError):
    status_code = 401
    title = "Authentication required"
    error_type = "https://scgip.local/problems/unauthorized"


class Forbidden(AppError):
    status_code = 403
    title = "Policy denied"
    error_type = "https://scgip.local/problems/forbidden"


class NotFound(AppError):
    status_code = 404
    title = "Not found"
    error_type = "https://scgip.local/problems/not-found"


class Conflict(AppError):
    status_code = 409
    title = "State conflict"
    error_type = "https://scgip.local/problems/conflict"


class Unprocessable(AppError):
    status_code = 422
    title = "Validation failed"
    error_type = "https://scgip.local/problems/validation"


class RateLimited(AppError):
    status_code = 429
    title = "Too many requests"
    error_type = "https://scgip.local/problems/rate-limited"


class ServiceUnavailable(AppError):
    status_code = 503
    title = "Dependency unavailable"
    error_type = "https://scgip.local/problems/dependency-unavailable"


def problem_response(request: Request, status: int, title: str, detail: str, error_type: str) -> JSONResponse:
    correlation_id = getattr(request.state, "correlation_id", "")
    return JSONResponse(
        status_code=status,
        content={
            "type": error_type,
            "title": title,
            "status": status,
            "detail": detail,
            "instance": str(request.url.path),
            "correlation_id": correlation_id,
        },
        media_type="application/problem+json",
    )


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    return problem_response(request, exc.status_code, exc.title, exc.detail, exc.error_type)


async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    # Never leak stack traces or internals to the client.
    return problem_response(
        request, 500, "Internal error", "An unexpected error occurred.",
        "https://scgip.local/problems/internal",
    )
