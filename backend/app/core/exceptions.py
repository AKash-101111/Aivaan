from typing import Optional
from fastapi import Request
from fastapi.responses import JSONResponse


class AppError(Exception):
    """Structured application error returned as consistent JSON."""

    def __init__(
        self,
        status_code: int,
        error_code: str,
        message: str,
        detail: Optional[str] = None,
        retryable: bool = False,
        action: Optional[str] = None,
        fallback_model: Optional[str] = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.message = message
        self.detail = detail
        self.retryable = retryable
        self.action = action
        self.fallback_model = fallback_model


async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
    error_body = {
        "code": exc.error_code,
        "message": exc.message,
        "detail": exc.detail,
        "retryable": exc.retryable,
        "action": exc.action,
    }
    if exc.fallback_model:
        error_body["fallback_model"] = exc.fallback_model
    return JSONResponse(status_code=exc.status_code, content={"error": error_body})
