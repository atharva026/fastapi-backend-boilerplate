import uuid
from fastapi import APIRouter, Depends, Path, status

from src.app.users.schemas import UserResponse, UserUpdate
from src.app.models.user import User
from src.app.users.dependencies import get_verified_user, get_user_service
from src.app.users.service import UserService
from src.app.common.response.schemas import ApiResponse
from src.app.common.response.response_groups import (
    UNAUTHORIZED_RESPONSES,
    USER_NOT_FOUND,
    EMAIL_NOT_VERIFIED_RESPONSE
)

router = APIRouter(
    prefix="/users",
    tags=["Users"]
)

@router.get(
    "/{user_id}", 
    response_model = ApiResponse[UserResponse],
    status_code = status.HTTP_200_OK,
    responses = {
        **USER_NOT_FOUND
    }
)
async def get_user(
    user_id: uuid.UUID = Path(..., description="User ID to retrieve"),
    user_service: UserService = Depends(get_user_service)
):
    """
    Get user by ID. This endpoint is public and does not require authentication.
    """
    user = await user_service.get_user_by_id_or_raise(user_id)
    return ApiResponse[UserResponse](data=user)
    
@router.patch(
    "/me",
    response_model = ApiResponse[UserResponse],
    status_code = status.HTTP_200_OK,
    responses = {
        **UNAUTHORIZED_RESPONSES,
        **EMAIL_NOT_VERIFIED_RESPONSE
    }
)
async def update_user(
    user_update: UserUpdate,
    current_user: User = Depends(get_verified_user),
    user_service: UserService = Depends(get_user_service)
):
    """Update the authenticated user's profile."""
    user = await user_service.update_current_user(
        current_user=current_user,
        user_update=user_update
    )
    return ApiResponse[UserResponse](data=user)
