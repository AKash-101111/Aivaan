from dataclasses import dataclass
from typing import Optional

from fastapi import Header

from app.core.exceptions import AppError
from app.services.database_service import get_supabase_client


@dataclass
class AuthenticatedUser:
    id: str
    email: Optional[str]
    full_name: str
    avatar_url: Optional[str]
    auth_provider: str


def get_current_user(authorization: Optional[str] = Header(default=None)) -> AuthenticatedUser:
    """Validate Supabase JWT Bearer token and return the verified user identity."""
    if not authorization or not authorization.startswith("Bearer "):
        raise AppError(
            status_code=401,
            error_code="UNAUTHORIZED",
            message="Authentication required. Please sign in again.",
            action="login",
        )

    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        raise AppError(
            status_code=401,
            error_code="UNAUTHORIZED",
            message="Missing authentication token.",
            action="login",
        )

    client = get_supabase_client()
    try:
        user_response = client.auth.get_user(token)
        user = getattr(user_response, "user", None)
        if not user or not getattr(user, "id", None):
            raise AppError(
                status_code=401,
                error_code="UNAUTHORIZED",
                message="Invalid or expired session. Please sign in again.",
                action="login",
            )
    except AppError:
        raise
    except Exception as exc:
        raise AppError(
            status_code=401,
            error_code="UNAUTHORIZED",
            message="Invalid or expired session. Please sign in again.",
            action="login",
        ) from exc

    meta = getattr(user, "user_metadata", None) or {}
    app_meta = getattr(user, "app_metadata", None) or {}
    email = getattr(user, "email", None)
    full_name = (
        meta.get("full_name")
        or meta.get("name")
        or (email.split("@")[0] if email else "User")
    )
    avatar_url = meta.get("avatar_url") or meta.get("picture")
    auth_provider = app_meta.get("provider") or "email"

    return AuthenticatedUser(
        id=str(user.id),
        email=email,
        full_name=str(full_name),
        avatar_url=avatar_url,
        auth_provider=str(auth_provider),
    )
