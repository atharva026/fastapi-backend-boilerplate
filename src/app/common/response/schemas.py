from typing import Any, Generic, Literal, Optional, TypeVar, Union
from pydantic import BaseModel

DataT = TypeVar("DataT")

class ApiResponse(BaseModel, Generic[DataT]):
    success: Literal[True] = True
    data: Optional[DataT] = None
    message: Optional[str] = None

class ValidationIssue(BaseModel):
    location: list[Union[str, int]]
    message: str
    type: str

class ApiError(BaseModel):
    code: str
    message: str
    details: Optional[Any] = None

class ApiErrorResponse(BaseModel):
    success: Literal[False] = False
    error: ApiError
