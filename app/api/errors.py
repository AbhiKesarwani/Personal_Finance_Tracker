"""Maps every failure to {"code", "message", "details"}. Raw input is never echoed or logged."""

import logging
import traceback

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.core.errors import DomainError
from app.schemas.errors import ErrorResponse

logger = logging.getLogger("fintrack")

STATUS_BY_CODE = {"DUPLICATE_TRANSACTION": 409, "TRANSACTION_NOT_FOUND": 404, "DATABASE_BUSY": 503}
CODE_BY_FIELD = {"amount": "INVALID_AMOUNT", "description": "INVALID_DESCRIPTION",
                 "transaction_type": "INVALID_TRANSACTION_TYPE", "category": "INVALID_CATEGORY",
                 "month": "INVALID_MONTH"}
MAX_ERRORS = 20


def error_response(status: int, code: str, message: str, details: dict | None = None,
                   headers: dict | None = None) -> JSONResponse:
    body = ErrorResponse(code=code, message=message, details=details or {})
    return JSONResponse(body.model_dump(), status_code=status, headers=headers)


def errors(*statuses: int) -> dict:
    """OpenAPI `responses` entries. Declaring 422 replaces FastAPI's default model."""
    return {status: {"model": ErrorResponse} for status in statuses}


def _safe(part: object) -> str:
    """Field names come from the client: bound their length and drop unencodable characters."""
    return str(part)[:64].encode("utf-8", "replace").decode("utf-8")


def _domain(_: Request, exc: DomainError) -> JSONResponse:
    status = STATUS_BY_CODE.get(exc.code, 422)
    headers = {"Retry-After": "1"} if status == 503 else None
    return error_response(status, exc.code, exc.message, exc.details, headers)


def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
    found, codes = [], set()
    for item in exc.errors():  # only loc, msg and type are used: never 'input' or 'ctx'
        location = item["loc"]
        codes.add(CODE_BY_FIELD.get(location[-1] if location else None, "INVALID_INPUT")
                  if item["type"] != "extra_forbidden" else "INVALID_INPUT")
        if len(found) < MAX_ERRORS:
            found.append({"field": ".".join(_safe(p) for p in location),
                          "message": item["msg"].removeprefix("Value error, ")})
    code = codes.pop() if len(codes) == 1 else "INVALID_INPUT"
    return error_response(422, code, "Request validation failed", {"errors": found})


def _http(_: Request, exc: HTTPException) -> JSONResponse:
    status = 422 if exc.status_code == 400 else exc.status_code  # 400: unparseable body
    code = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED", 422: "INVALID_INPUT"}.get(status, "HTTP_ERROR")
    return error_response(status, code, str(exc.detail), headers=exc.headers)


class UnexpectedErrorMiddleware:
    """Sanitized 500. Inside CORS, so the browser can read it.

    Exception messages can contain SQL parameters (descriptions, amounts), so only the
    type and the code locations are logged.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":  # startup failures must reach the server unchanged
            await self.app(scope, receive, send)
            return
        started = False

        async def tracking_send(message):
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, receive, tracking_send)
        except Exception as exc:
            logger.error("unhandled %s on %s\n%s", type(exc).__name__, scope.get("method"),
                         "".join(traceback.format_tb(exc.__traceback__)))
            if started:
                raise
            await error_response(500, "INTERNAL_ERROR", "Unexpected internal error")(scope, receive, send)


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(DomainError, _domain)
    app.add_exception_handler(RequestValidationError, _validation)
    app.add_exception_handler(HTTPException, _http)
