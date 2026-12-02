from typing import Any, Optional

from src.app.common.response.schemas import ApiError, ApiErrorResponse

def build_example(
    *,
    summary: str,
    code: str,
    message: str,
    details: Optional[Any] = None,
):
    return {
        "summary": summary,
        "value": ApiErrorResponse(
            error=ApiError(code=code, message=message, details=details)
        ).model_dump(mode="json", exclude_none=True),
    }
