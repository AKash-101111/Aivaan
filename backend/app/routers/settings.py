import hashlib
from threading import Lock
import time

from fastapi import APIRouter, Depends

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import mask_api_key
from app.dependencies.auth import AuthenticatedUser, get_current_user
from app.schemas.models import (
    ApiSettingsResponse,
    SaveApiKeyRequest,
    TestApiKeyRequest,
    TestApiKeyResponse,
    UpdateModelRequest,
)
from app.services.database_service import DatabaseService
from app.services.encryption_service import EncryptionService
from app.services.gemini_service import (
    GeminiService,
    SUPPORTED_GEMINI_MODELS,
    _normalize_model_id,
)

router = APIRouter(prefix="/api/settings", tags=["API Settings"])

# Short-lived in-memory verification cache keyed by (user_id, sha256(api_key), model_id)
_VERIFICATION_TTL_SECONDS = 300.0
_verified_cache: dict[tuple[str, str, str], float] = {}
_cache_lock = Lock()


def _key_digest(api_key: str) -> str:
    return hashlib.sha256(api_key.strip().encode("utf-8")).hexdigest()


def _mark_verified(user_id: str, api_key: str, model_id: str) -> None:
    key = (user_id, _key_digest(api_key), _normalize_model_id(model_id))
    with _cache_lock:
        _verified_cache[key] = time.monotonic()


def _is_recently_verified(user_id: str, api_key: str, model_id: str) -> bool:
    key = (user_id, _key_digest(api_key), _normalize_model_id(model_id))
    with _cache_lock:
        ts = _verified_cache.get(key)
        if ts is None:
            return False
        if (time.monotonic() - ts) > _VERIFICATION_TTL_SECONDS:
            _verified_cache.pop(key, None)
            return False
        return True


def _clear_user_verifications(user_id: str) -> None:
    with _cache_lock:
        for k in [k for k in _verified_cache if k[0] == user_id]:
            _verified_cache.pop(k, None)


def get_db() -> DatabaseService:
    return DatabaseService()


def get_encryption() -> EncryptionService:
    return EncryptionService(get_settings().api_key_encryption_secret)


def get_gemini() -> GeminiService:
    return GeminiService()


def _resolve_user_model(record: dict | None, requested_model: str | None = None) -> str:
    if requested_model and requested_model.strip():
        return _normalize_model_id(requested_model)
    if record and record.get("selected_model"):
        return _normalize_model_id(str(record["selected_model"]))
    return _normalize_model_id(get_settings().gemini_model)


@router.get("", response_model=ApiSettingsResponse)
def get_api_settings(
    user: AuthenticatedUser = Depends(get_current_user),
    db: DatabaseService = Depends(get_db),
    encryption: EncryptionService = Depends(get_encryption),
) -> ApiSettingsResponse:
    record = db.get_api_settings(user.id)
    selected_model = _resolve_user_model(record)
    if not record or not record.get("encrypted_api_key"):
        return ApiSettingsResponse(
            provider="google_gemini",
            has_api_key=False,
            masked_api_key=None,
            configured_model=selected_model,
            selected_model=selected_model,
            available_models=list(SUPPORTED_GEMINI_MODELS),
            connection_status="not_configured",
            updated_at=record.get("updated_at") if record else None,
        )

    connection_status: str = "saved_unverified"
    try:
        plain_key = encryption.decrypt_api_key(record["encrypted_api_key"])
        if _is_recently_verified(user.id, plain_key, selected_model):
            connection_status = "verified"
    except AppError:
        connection_status = "saved_unverified"

    return ApiSettingsResponse(
        provider="google_gemini",
        has_api_key=True,
        masked_api_key=mask_api_key(record.get("key_last_four")),
        configured_model=selected_model,
        selected_model=selected_model,
        available_models=list(SUPPORTED_GEMINI_MODELS),
        connection_status=connection_status,  # type: ignore[arg-type]
        updated_at=record.get("updated_at"),
    )


@router.post("/test", response_model=TestApiKeyResponse)
async def test_api_key(
    body: TestApiKeyRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db: DatabaseService = Depends(get_db),
    encryption: EncryptionService = Depends(get_encryption),
    gemini: GeminiService = Depends(get_gemini),
) -> TestApiKeyResponse:
    record = db.get_api_settings(user.id)
    selected_model = _resolve_user_model(record, body.model)
    api_key = body.api_key.strip() if body.api_key else None
    if api_key is not None and len(api_key) < 10:
        raise AppError(
            status_code=400,
            error_code="INVALID_API_KEY",
            message="Your Gemini API key is invalid. Please update your API key in Settings.",
            action="update_api_key",
        )

    if not api_key:
        if not record or not record.get("encrypted_api_key"):
            raise AppError(
                status_code=400,
                error_code="MISSING_API_KEY",
                message="Please enter a Gemini API key to test the connection.",
                action="configure_api_key",
            )
        api_key = encryption.decrypt_api_key(record["encrypted_api_key"])

    await gemini.verify_model_generation(api_key, selected_model)
    _mark_verified(user.id, api_key, selected_model)

    return TestApiKeyResponse(
        valid=True,
        status="verified",
        message=f"Connection verified using {selected_model}.",
        model=selected_model,
    )


@router.put("/api-key", response_model=ApiSettingsResponse)
async def save_api_key(
    body: SaveApiKeyRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db: DatabaseService = Depends(get_db),
    encryption: EncryptionService = Depends(get_encryption),
    gemini: GeminiService = Depends(get_gemini),
) -> ApiSettingsResponse:
    existing = db.get_api_settings(user.id)
    selected_model = _resolve_user_model(existing, body.selected_model)
    plain_key = body.api_key.strip()
    if len(plain_key) < 10:
        raise AppError(
            status_code=400,
            error_code="INVALID_API_KEY",
            message="Your Gemini API key is invalid. Please enter a valid Gemini API key.",
            action="update_api_key",
        )

    if not _is_recently_verified(user.id, plain_key, selected_model):
        await gemini.verify_model_generation(plain_key, selected_model)
        _mark_verified(user.id, plain_key, selected_model)

    encrypted_key, last_four = encryption.encrypt_api_key(plain_key)
    saved = db.upsert_api_settings(
        user_id=user.id,
        encrypted_api_key=encrypted_key,
        key_last_four=last_four,
        selected_model=selected_model,
    )
    return ApiSettingsResponse(
        provider="google_gemini",
        has_api_key=True,
        masked_api_key=mask_api_key(saved.get("key_last_four")),
        configured_model=selected_model,
        selected_model=selected_model,
        available_models=list(SUPPORTED_GEMINI_MODELS),
        connection_status="verified",
        updated_at=saved.get("updated_at"),
    )


@router.patch("/model", response_model=ApiSettingsResponse)
def update_selected_model(
    body: UpdateModelRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db: DatabaseService = Depends(get_db),
    encryption: EncryptionService = Depends(get_encryption),
) -> ApiSettingsResponse:
    selected_model = _normalize_model_id(body.selected_model)
    saved = db.upsert_api_settings(
        user_id=user.id,
        encrypted_api_key=None,
        key_last_four=None,
        selected_model=selected_model,
    )
    has_key = bool(saved.get("encrypted_api_key"))
    connection_status: str = "not_configured"
    if has_key:
        connection_status = "saved_unverified"
        try:
            plain_key = encryption.decrypt_api_key(saved["encrypted_api_key"])
            if _is_recently_verified(user.id, plain_key, selected_model):
                connection_status = "verified"
        except AppError:
            connection_status = "saved_unverified"

    return ApiSettingsResponse(
        provider="google_gemini",
        has_api_key=has_key,
        masked_api_key=mask_api_key(saved.get("key_last_four")) if has_key else None,
        configured_model=selected_model,
        selected_model=selected_model,
        available_models=list(SUPPORTED_GEMINI_MODELS),
        connection_status=connection_status,  # type: ignore[arg-type]
        updated_at=saved.get("updated_at"),
    )


@router.delete("/api-key", response_model=ApiSettingsResponse)
def delete_api_key(
    user: AuthenticatedUser = Depends(get_current_user),
    db: DatabaseService = Depends(get_db),
) -> ApiSettingsResponse:
    db.remove_api_key(user.id)
    _clear_user_verifications(user.id)
    record = db.get_api_settings(user.id)
    selected_model = _resolve_user_model(record)
    return ApiSettingsResponse(
        provider="google_gemini",
        has_api_key=False,
        masked_api_key=None,
        configured_model=selected_model,
        selected_model=selected_model,
        available_models=list(SUPPORTED_GEMINI_MODELS),
        connection_status="not_configured",
        updated_at=record.get("updated_at") if record else None,
    )
