"""The one error shape of the API (BR-U4-17 to BR-U4-19).

Every answer that is not a success is ``{"error": {"code": "...", "message": "..."}}``.
Each code has one HTTP status and one fixed English message. No message holds the text of
an exception, a value that was sent, a path of the laptop, or a setting.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from reporttrace.api.schemas import REASON_TYPE

logger = logging.getLogger(__name__)

VALIDATION_ERROR = "VALIDATION_ERROR"
TICKER_NOT_FOUND = "TICKER_NOT_FOUND"
YEAR_NOT_AVAILABLE = "YEAR_NOT_AVAILABLE"
EVIDENCE_NOT_FOUND = "EVIDENCE_NOT_FOUND"
FIGURE_NOT_FOUND = "FIGURE_NOT_FOUND"
LIBRARY_NOT_READY = "LIBRARY_NOT_READY"
NOT_FOUND = "NOT_FOUND"
METHOD_NOT_ALLOWED = "METHOD_NOT_ALLOWED"
INTERNAL_ERROR = "INTERNAL_ERROR"

# Code -> (HTTP status, fixed message). The messages of the first and of the sixth code are
# completed by ``validation_error`` and ``library_not_ready``.
ERRORS: dict[str, tuple[int, str]] = {
    VALIDATION_ERROR: (422, "The request is not valid."),
    TICKER_NOT_FOUND: (404, "This company is not in the library."),
    YEAR_NOT_AVAILABLE: (
        404,
        "The library has no report of this company for one of the fiscal years.",
    ),
    EVIDENCE_NOT_FOUND: (404, "Evidence not found."),
    FIGURE_NOT_FOUND: (404, "Figure not found."),
    LIBRARY_NOT_READY: (503, "The report library is not ready."),
    NOT_FOUND: (404, "This address does not exist."),
    METHOD_NOT_ALLOWED: (405, "This method is not allowed for this address."),
    INTERNAL_ERROR: (500, "ReportTrace could not complete the request. Try again."),
}

GENERAL_REASON = "is not valid"
# Reasons for the error types of Pydantic. None of them repeats the value that was sent.
REASONS: dict[str, str] = {
    "missing": "is required",
    "string_type": "must be text",
    "string_pattern_mismatch": "does not have the right form",
    "string_too_short": "is too short",
    "string_too_long": "is too long",
    "int_type": "must be a whole number",
    "int_parsing": "must be a whole number",
    "int_from_float": "must be a whole number",
    "greater_than_equal": "is out of range",
    "less_than_equal": "is out of range",
    "list_type": "must be a list",
    "too_short": "has too few items",
    "too_long": "has too many items",
    "literal_error": "is not one of the allowed values",
    "enum": "is not one of the allowed values",
    "bool_parsing": "must be true or false",
    "model_attributes_type": "must be an object",
    "dict_type": "must be an object",
    "json_invalid": "must be valid JSON",
    "extra_forbidden": "holds a field that is not known",
}
# For these types the place of the error is text that the client sent, so it is not named.
_BODY_ONLY = frozenset({"json_invalid", "extra_forbidden", "model_attributes_type"})
_PLACES = frozenset({"body", "query", "path", "header", "cookie"})


class ApiError(Exception):
    """A refusal of the API with its code, its HTTP status, and its fixed message."""

    def __init__(self, code: str, message: str | None = None) -> None:
        status, fixed = ERRORS[code]
        super().__init__(code)
        self.code = code
        self.status = status
        self.message = message or fixed


def validation_error(field: str, reason: str) -> ApiError:
    """A refused field. ``field`` and ``reason`` are names and phrases of the code, never
    text of the request."""
    return ApiError(VALIDATION_ERROR, f"The request is not valid: {field}: {reason}.")


def library_not_ready(message: str, recovery: str) -> ApiError:
    """The library cannot be used: the message of the first problem and its way to recover."""
    return ApiError(LIBRARY_NOT_READY, f"The report library is not ready. {message} {recovery}")


def error_body(code: str, message: str | None = None) -> dict[str, dict[str, str]]:
    """The one error shape."""
    return {"error": {"code": code, "message": message or ERRORS[code][1]}}


def error_response(code: str, message: str | None = None) -> JSONResponse:
    """The JSON answer of an error, with the status of its code."""
    return JSONResponse(
        error_body(code, message),
        status_code=ERRORS[code][0],
        headers={"Cache-Control": "no-store"},
    )


def _field_of(error: dict[str, Any]) -> str:
    """The name of the refused field: a name of the schema, never text that was sent."""
    if error.get("type") in _BODY_ONLY:
        return "body"
    place: Sequence[Any] = error.get("loc") or ()
    names = [part for part in place if isinstance(part, str) and part not in _PLACES]
    if names:
        return names[0]
    return str(place[0]) if place and place[0] in _PLACES else "request"


def _reason_of(error: dict[str, Any]) -> str:
    kind = str(error.get("type", ""))
    if kind == REASON_TYPE:
        return str(error.get("msg", GENERAL_REASON))
    return REASONS.get(kind, GENERAL_REASON)


def validation_message(errors: Sequence[dict[str, Any]]) -> str:
    """The message for the first failed check of a request (BR-U4-18)."""
    if not errors:
        return ERRORS[VALIDATION_ERROR][1]
    first = errors[0]
    return f"The request is not valid: {_field_of(first)}: {_reason_of(first)}."


def _on_api_error(_request: Request, error: Exception) -> JSONResponse:
    if isinstance(error, ApiError):
        return error_response(error.code, error.message)
    return error_response(INTERNAL_ERROR)


def _on_validation_error(_request: Request, error: Exception) -> JSONResponse:
    errors = error.errors() if isinstance(error, RequestValidationError) else []
    return error_response(VALIDATION_ERROR, validation_message(list(errors)))


def _on_http_error(_request: Request, error: Exception) -> JSONResponse:
    status = error.status_code if isinstance(error, StarletteHTTPException) else 500
    if status == 404:
        return error_response(NOT_FOUND)
    if status == 405:
        return error_response(METHOD_NOT_ALLOWED)
    return error_response(INTERNAL_ERROR)


def _on_any_error(_request: Request, error: Exception) -> JSONResponse:
    # Only the type is logged: the text of an exception may hold a path or a setting.
    logger.error("request failed: %s", type(error).__name__)
    return error_response(INTERNAL_ERROR)


def add_error_handlers(app: FastAPI) -> None:
    """Register the handlers, so that every failure has the one shape (BR-U4-17)."""
    app.add_exception_handler(ApiError, _on_api_error)
    app.add_exception_handler(RequestValidationError, _on_validation_error)
    app.add_exception_handler(StarletteHTTPException, _on_http_error)
    app.add_exception_handler(Exception, _on_any_error)
