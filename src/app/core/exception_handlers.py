from typing import Any, Mapping, Optional

from fastapi import HTTPException, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError

from src.app.common.response.schemas import (
    ApiError,
    ApiErrorResponse,
    ValidationIssue,
)
from src.app.core.exceptions import AppException
from src.app.core.logging import get_logger

logger = get_logger(__name__)

def _error_response(
    status_code: int,
    code: str,
    message: str,
    details: Any = None,
    headers: Optional[Mapping[str, str]] = None,
) -> JSONResponse:
    body = ApiErrorResponse(
        error=ApiError(code=code, message=message, details=details)
    )
    return JSONResponse(
        status_code=status_code,
        content=body.model_dump(mode="json", exclude_none=True),
        headers=headers,
    )

# AppException handler
def app_exception_handler(
    request: Request, 
    exc: AppException
):
    logger.error(
        f"AppException: {exc.status_code} | {exc.code} | {exc.message} - Path: {request.url}",
        exc_info=exc,  # exc_info includes traceback
    )

    return _error_response(
        status_code=exc.status_code,
        code=exc.code,
        message=exc.message,
    )

# Request validation exception handler
def validation_exception_handler(
    request: Request, 
    exc: RequestValidationError
):
    logger.info("Request validation error", exc_info=exc) # exc_info includes traceback

    issues = [
        ValidationIssue(
            location=error["loc"],
            message=error["msg"],
            type=error["type"],
        )
        for error in exc.errors()
    ]
    return _error_response(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        code="REQUEST_VALIDATION_ERROR",
        message="Request validation failed",
        details=[issue.model_dump(mode="json") for issue in issues],
    )

# HTTPException handler (for exceptions raised with HTTPException)
def http_exception_handler(
    request: Request, 
    exc: HTTPException
):
    logger.error("HTTPException:", exc_info=exc) # exc_info includes traceback

    if isinstance(exc.detail, str):
        message = exc.detail
        details = None
    else:
        message = "HTTP error"
        details = jsonable_encoder(exc.detail)

    return _error_response(
        status_code=exc.status_code,
        code="HTTP_ERROR",
        message=message,
        details=details,
        headers=exc.headers,
    )

# Unhandled exception handler
def unhandled_exception_handler(
    request: Request, 
    exc: Exception
):
    logger.error("Unhandled exception:", exc_info=exc) # exc_info includes traceback

    return _error_response(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        code="INTERNAL_SERVER_ERROR",
        message="Something went wrong",
    )
