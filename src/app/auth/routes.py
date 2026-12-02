from fastapi import APIRouter, Depends, Response, status, Request, BackgroundTasks
from fastapi.responses import JSONResponse

from src.app.core.config import config

from src.app.models.user import User
from src.app.users.schemas import UserCreate, UserResponse
from src.app.users.dependencies import get_current_user
from src.app.auth.dependencies import get_auth_service
from src.app.auth.schemas import (
    LoginRequest, 
    ForgotPasswordRequest,
    ResetPasswordRequest,
    ResendVerificationRequest
)
from src.app.auth.service import AuthService
from src.app.common.response.response_groups import( 
    UNAUTHORIZED_RESPONSES,
    USER_ALREADY_EXISTS,
    INTERNAL_SERVER_ERROR, 
    USER_NOT_FOUND,
    INVALID_OR_EXPIRED_TOKEN_RESPONSE,
)
from src.app.common.response.examples import INVALID_CREDENTIALS_EXAMPLE
from src.app.common.response.response_builder import ResponseBuilder
from src.app.common.response.schemas import ApiResponse
from src.app.utils.get_cookie_options import get_cookie_options
from src.app.core.logging import get_logger
from src.app.core.exceptions import UnexpectedException

logger = get_logger(__name__)

router = APIRouter()

@router.post(
    "/signup", 
    response_model = ApiResponse[None],
    status_code = status.HTTP_201_CREATED,
    responses = {
        status.HTTP_201_CREATED: {
            "description": "Account created",
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "data": None,
                        "message": (
                            "Account created successfully. "
                            "Please check your email to verify your account."
                        ),
                    }
                }
            },
        },
        **USER_ALREADY_EXISTS,
        **INTERNAL_SERVER_ERROR
    }
)
async def signup(
    user_data: UserCreate, 
    background_tasks: BackgroundTasks,
    auth_service: AuthService = Depends(get_auth_service)
):
    """Register a new user"""
    user = await auth_service.create_user(user_data)

    # Send verification email - background task to avoid blocking response
    auth_service.queue_verification_email(
        user_id=str(user.id),
        email=user.email,
        name=user.name,
        background_tasks=background_tasks
    )

    return ApiResponse[None](
        message="Account created successfully. Please check your email to verify your account."
    )

@router.post(
    "/login", 
    response_model = ApiResponse[None],
    responses = {
        status.HTTP_200_OK: {
            "description": "User logged in successfully",
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "data": None,
                        "message": "Login successful",
                    }
                }
            }
        },
        **ResponseBuilder.build(status.HTTP_401_UNAUTHORIZED, INVALID_CREDENTIALS_EXAMPLE),
        **INTERNAL_SERVER_ERROR
    }
)
async def login(
    login_data: LoginRequest, 
    request: Request,
    auth_service: AuthService = Depends(get_auth_service)
):
    """Authenticate user and set tokens in cookies"""

    user = await auth_service.authenticate_user(login_data)

    access_token, refresh_token = await auth_service.create_tokens_for_user(user)
    
    cookie_opts = get_cookie_options(request)

    response = JSONResponse(
        status_code= status.HTTP_200_OK,
        content=ApiResponse[None](message="Login successful").model_dump(mode="json"),
    )

    response.set_cookie(
        key="access_token",
        value=access_token,
        **cookie_opts,
        max_age=config.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60  # in seconds
    )

    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        **cookie_opts,
        max_age=config.JWT_REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60 # in seconds
    )

    return response

@router.post(
    "/refresh",
    response_model = ApiResponse[None],
    responses = {
        status.HTTP_200_OK : {
            "description": "Access Token refreshed successfully",
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "data": None,
                        "message": "Access token refreshed"
                    }
                }
            }
        },
        **INVALID_OR_EXPIRED_TOKEN_RESPONSE,
        **USER_NOT_FOUND,
        **INTERNAL_SERVER_ERROR
    }
)
async def refresh_token(
    request: Request, 
    auth_service: AuthService = Depends(get_auth_service)
):
    """Refresh access token using refresh token and set cookie"""
    # Extract refresh token from HttpOnly cookie
    refresh_token = request.cookies.get("refresh_token")

    # Validate & generate new access token
    access_token = await auth_service.refresh_access_token(refresh_token)

    cookie_opts = get_cookie_options(request)

    response = JSONResponse(
        status_code= status.HTTP_200_OK,
        content=ApiResponse[None](
            message="Access token refreshed"
        ).model_dump(mode="json")
    )

    response.set_cookie(
        key="access_token",
        value=access_token,
        **cookie_opts,
        max_age=config.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60 # in seconds
    )

    return response

@router.get(
    "/verify-email",
    response_model=ApiResponse[None],
    responses = {
        status.HTTP_200_OK : {
            "description": "Email verified successfully",
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "data": None,
                        "message": "Email verified successfully"
                    }
                }
            }
        },
        **INVALID_OR_EXPIRED_TOKEN_RESPONSE,
        **USER_NOT_FOUND,
        **INTERNAL_SERVER_ERROR
    }
)
async def verify_email(
    token: str,
    background_tasks: BackgroundTasks,
    auth_service: AuthService = Depends(get_auth_service)
):
    """Verify email address via signed token link."""
    res = await auth_service.verify_email(token)

    if res == "already_verified":
        return ApiResponse[None](message="Email already verified")

    background_tasks.add_task(
        auth_service.email_service.send_welcome_email,
        user_id=res.id,
        to_email=res.email,
        name=res.name
    ) 

    return ApiResponse[None](message="Email verified successfully")

@router.post(
    "/resend-verification",
    response_model=ApiResponse[None],
    responses = {
        status.HTTP_200_OK : {
            "description": "A new verification link has been sentto email successfully",
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "data": None,
                        "message": "If the email exists and is unverified, a new verification link has been sent"
                    }
                }
            }
        },
        **INTERNAL_SERVER_ERROR
    }
)
async def resend_verification(
    request_data: ResendVerificationRequest,
    background_tasks: BackgroundTasks,
    auth_service: AuthService = Depends(get_auth_service)
):
    """Re-send verification email. Always 200 to prevent enumeration."""
    await auth_service.resend_verification_email(
        request_data.email,
        background_tasks
    )

    return ApiResponse[None](
        message="If the email exists and is unverified, a new verification link has been sent"
    )

@router.post(
    "/forgot-password",
    response_model=ApiResponse[None],
    responses = {
        status.HTTP_200_OK : {
            "description": "Password reset link sent to email successfully",
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "data": None,
                        "message": "If the email exists, a password reset link has been sent"
                    }
                }
            }
        },
        **INTERNAL_SERVER_ERROR
    }
)
async def forgot_password(
    request_data: ForgotPasswordRequest,
    background_tasks: BackgroundTasks,
    auth_service: AuthService = Depends(get_auth_service)
):
    """Send password reset email"""
    await auth_service.forgot_password(request_data.email, background_tasks)
        
    return ApiResponse[None](
        message="If the email exists in our system, a password reset link has been sent"
    )

@router.post(
    "/reset-password",
    response_model=ApiResponse[None],
    responses = {
        status.HTTP_200_OK : {
            "description": "Password reset successfully",
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "data": None,
                        "message": "Password reset successfully"
                    }
                }
            }
        },
        **INVALID_OR_EXPIRED_TOKEN_RESPONSE,
        **USER_NOT_FOUND,
        **INTERNAL_SERVER_ERROR
    }
)
async def reset_password(
    reset_data: ResetPasswordRequest,
    auth_service: AuthService = Depends(get_auth_service)
):
    """Reset password using reset token"""
    success = await auth_service.reset_password(reset_data.token, reset_data.new_password)
    if not success:
        raise UnexpectedException()

    return ApiResponse[None](message="Password reset successfully")

@router.get(
    "/me", 
    response_model = ApiResponse[UserResponse],
    responses = {
        **UNAUTHORIZED_RESPONSES,
        **USER_NOT_FOUND,
        **INTERNAL_SERVER_ERROR
    }
)
def get_current_user_info(current_user: User = Depends(get_current_user)):
    """
    Return the currently authenticated user's profile.
    This endpoint only requires authentication. Email verification is
    not required so the frontend can hydrate the authenticated user
    and determine the verification status.
    """
    return ApiResponse[UserResponse](data=current_user)

@router.post(
    "/logout",
    response_model=ApiResponse[None],
    responses = {
        status.HTTP_200_OK : {
            "description": "User logged out successfully",
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "data": None,
                        "message": "Logout successful"
                    }
                }
            }
        },
        **INTERNAL_SERVER_ERROR
    }
)
async def logout(
    request: Request, 
    response: Response,
    auth_service: AuthService = Depends(get_auth_service)
):
    """
    Logout user by clearing cookies (access_token + refresh_token).
    """
    try:
        await auth_service.logout_user(
            request.cookies.get("access_token"),
            request.cookies.get("refresh_token")
        )
    except Exception as e:
        logger.warning(f"(auth) Logout cleanup failed: {str(e)}")
        # Don't raise — logout should still succeed

    cookie_opts = get_cookie_options(request)

    response.delete_cookie("access_token", **cookie_opts)
    response.delete_cookie("refresh_token", **cookie_opts)

    return ApiResponse[None](message="Logout successful")
