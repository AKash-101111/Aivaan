from fastapi import APIRouter, Depends

from app.dependencies.auth import AuthenticatedUser, get_current_user
from app.schemas.models import ProfileResponse, ProfileUpdateRequest
from app.services.database_service import DatabaseService

router = APIRouter(prefix="/api/profile", tags=["Profile"])


def get_db() -> DatabaseService:
    return DatabaseService()


@router.get("", response_model=ProfileResponse)
def get_profile(
    user: AuthenticatedUser = Depends(get_current_user),
    db: DatabaseService = Depends(get_db),
) -> ProfileResponse:
    profile = db.get_or_create_profile(
        user_id=user.id,
        full_name=user.full_name,
        avatar_url=user.avatar_url,
    )
    return ProfileResponse(
        id=profile["id"],
        full_name=profile.get("full_name") or user.full_name,
        email=user.email,
        avatar_url=profile.get("avatar_url") or user.avatar_url,
        auth_provider=user.auth_provider,
        theme=profile.get("theme", "system"),
        preferred_language=profile.get("preferred_language", "English"),
        chat_history_enabled=profile.get("chat_history_enabled", True),
        created_at=profile.get("created_at"),
        updated_at=profile.get("updated_at"),
    )


@router.patch("", response_model=ProfileResponse)
def update_profile(
    body: ProfileUpdateRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db: DatabaseService = Depends(get_db),
) -> ProfileResponse:
    updates = body.model_dump(exclude_none=True)
    if "full_name" in updates:
        updates["full_name"] = updates["full_name"].strip()
    db.get_or_create_profile(
        user_id=user.id,
        full_name=user.full_name,
        avatar_url=user.avatar_url,
    )
    profile = db.update_profile(user.id, updates)
    return ProfileResponse(
        id=profile["id"],
        full_name=profile.get("full_name") or user.full_name,
        email=user.email,
        avatar_url=profile.get("avatar_url") or user.avatar_url,
        auth_provider=user.auth_provider,
        theme=profile.get("theme", "system"),
        preferred_language=profile.get("preferred_language", "English"),
        chat_history_enabled=profile.get("chat_history_enabled", True),
        created_at=profile.get("created_at"),
        updated_at=profile.get("updated_at"),
    )
