import asyncio
import hashlib
from threading import Lock
import time
from typing import Any, Optional

from fastapi import APIRouter, Depends

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import mask_api_key
from app.dependencies.auth import AuthenticatedUser, get_current_user
from app.schemas.models import (
    ApiSettingsResponse,
    DiscoverModelsRequest,
    DiscoverModelsResponse,
    ModelInfo,
    SaveApiKeyRequest,
    TestApiKeyRequest,
    TestApiKeyResponse,
    UpdateModelRequest,
)
from app.services.database_service import DatabaseService
from app.services.encryption_service import EncryptionService
from app.services.gemini_service import (
    GeminiService,
    _normalize_model_id,
    pick_default_model,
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


def _resolve_user_model(
    record: dict | None,
    requested_model: str | None = None,
    discovered_models: Optional[list[dict[str, Any]]] = None,
) -> str:
    if requested_model and requested_model.strip():
        return _normalize_model_id(requested_model)
    if record and record.get("selected_model"):
        return _normalize_model_id(str(record["selected_model"]))
    env_model = get_settings().gemini_model
    if env_model:
        return _normalize_model_id(env_model)
    if discovered_models:
        picked = pick_default_model(discovered_models)
        if picked:
            return picked
    return ""


async def _safe_discover_models(
    gemini: GeminiService, api_key: str, force_refresh: bool = False
) -> tuple[list[ModelInfo], list[dict[str, Any]], Optional[str]]:
    list_fn = getattr(gemini, "list_available_models", None)
    if not callable(list_fn):
        return [], [], None
    try:
        raw_models = await list_fn(api_key, force_refresh=force_refresh)
        model_infos = [ModelInfo(**m) for m in raw_models]
        return model_infos, raw_models, None
    except AppError as exc:
        return [], [], exc.message
    except Exception:
        return [], [], "Could not discover models for this API key."


@router.get("", response_model=ApiSettingsResponse)
async def get_api_settings(
    user: AuthenticatedUser = Depends(get_current_user),
    db: DatabaseService = Depends(get_db),
    encryption: EncryptionService = Depends(get_encryption),
    gemini: GeminiService = Depends(get_gemini),
) -> ApiSettingsResponse:
    record = await asyncio.to_thread(db.get_api_settings, user.id)
    if not record or not record.get("encrypted_api_key"):
        selected_model = _resolve_user_model(record)
        return ApiSettingsResponse(
            provider="google_gemini",
            has_api_key=False,
            masked_api_key=None,
            configured_model=selected_model,
            selected_model=selected_model or None,
            available_models=[],
            models=[],
            connection_status="not_configured",
            updated_at=record.get("updated_at") if record else None,
        )

    connection_status: str = "saved_unverified"
    model_infos: list[ModelInfo] = []
    raw_models: list[dict[str, Any]] = []
    discovery_error: Optional[str] = None
    plain_key: Optional[str] = None

    try:
        plain_key = encryption.decrypt_api_key(record["encrypted_api_key"])
        model_infos, raw_models, discovery_error = await _safe_discover_models(gemini, plain_key)
    except AppError as exc:
        discovery_error = exc.message

    selected_model = _resolve_user_model(record, discovered_models=raw_models)
    if plain_key and selected_model and _is_recently_verified(user.id, plain_key, selected_model):
        connection_status = "verified"

    return ApiSettingsResponse(
        provider="google_gemini",
        has_api_key=True,
        masked_api_key=mask_api_key(record.get("key_last_four")),
        configured_model=selected_model,
        selected_model=selected_model or None,
        available_models=[m.id for m in model_infos],
        models=model_infos,
        discovery_error=discovery_error,
        connection_status=connection_status,  # type: ignore[arg-type]
        updated_at=record.get("updated_at"),
    )


@router.post("/models/discover", response_model=DiscoverModelsResponse)
async def discover_models(
    body: DiscoverModelsRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db: DatabaseService = Depends(get_db),
    encryption: EncryptionService = Depends(get_encryption),
    gemini: GeminiService = Depends(get_gemini),
) -> DiscoverModelsResponse:
    api_key = body.api_key.strip() if body.api_key else None
    if api_key is not None and len(api_key) < 10:
        raise AppError(
            status_code=400,
            error_code="INVALID_API_KEY",
            message="Your Gemini API key is invalid. Please enter a valid Gemini API key.",
            action="update_api_key",
        )
    if not api_key:
        record = await asyncio.to_thread(db.get_api_settings, user.id)
        if not record or not record.get("encrypted_api_key"):
            raise AppError(
                status_code=400,
                error_code="MISSING_API_KEY",
                message="Please enter a Gemini API key to discover available models.",
                action="configure_api_key",
            )
        api_key = encryption.decrypt_api_key(record["encrypted_api_key"])

    list_fn = getattr(gemini, "list_available_models", None)
    raw_models = await list_fn(api_key, force_refresh=body.force_refresh) if callable(list_fn) else []
    model_infos = [ModelInfo(**m) for m in raw_models]
    return DiscoverModelsResponse(
        models=model_infos,
        default_model=pick_default_model(raw_models),
    )


@router.post("/test", response_model=TestApiKeyResponse)
async def test_api_key(
    body: TestApiKeyRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db: DatabaseService = Depends(get_db),
    encryption: EncryptionService = Depends(get_encryption),
    gemini: GeminiService = Depends(get_gemini),
) -> TestApiKeyResponse:
    record = await asyncio.to_thread(db.get_api_settings, user.id)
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

    selected_model = _resolve_user_model(record, body.model)
    if not selected_model:
        _, raw_models, _ = await _safe_discover_models(gemini, api_key)
        selected_model = _resolve_user_model(record, body.model, discovered_models=raw_models)
    if not selected_model:
        raise AppError(
            status_code=400,
            error_code="UNSUPPORTED_MODEL",
            message="Please select a Gemini model before testing the connection.",
            action="change_model",
        )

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
    existing = await asyncio.to_thread(db.get_api_settings, user.id)
    plain_key = body.api_key.strip()
    if len(plain_key) < 10:
        raise AppError(
            status_code=400,
            error_code="INVALID_API_KEY",
            message="Your Gemini API key is invalid. Please enter a valid Gemini API key.",
            action="update_api_key",
        )

    model_infos, raw_models, discovery_error = await _safe_discover_models(gemini, plain_key)
    selected_model = _resolve_user_model(existing, body.selected_model, discovered_models=raw_models)
    if not selected_model:
        raise AppError(
            status_code=400,
            error_code="UNSUPPORTED_MODEL",
            message="No compatible Gemini text-generation model was selected or discovered for this API key.",
            action="change_model",
        )

    if not _is_recently_verified(user.id, plain_key, selected_model):
        await gemini.verify_model_generation(plain_key, selected_model)
        _mark_verified(user.id, plain_key, selected_model)

    encrypted_key, last_four = encryption.encrypt_api_key(plain_key)
    saved = await asyncio.to_thread(
        db.upsert_api_settings,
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
        available_models=[m.id for m in model_infos],
        models=model_infos,
        discovery_error=discovery_error,
        connection_status="verified",
        updated_at=saved.get("updated_at"),
    )


@router.patch("/model", response_model=ApiSettingsResponse)
async def update_selected_model(
    body: UpdateModelRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db: DatabaseService = Depends(get_db),
    encryption: EncryptionService = Depends(get_encryption),
    gemini: GeminiService = Depends(get_gemini),
) -> ApiSettingsResponse:
    selected_model = _normalize_model_id(body.selected_model)
    saved = await asyncio.to_thread(
        db.upsert_api_settings,
        user_id=user.id,
        encrypted_api_key=None,
        key_last_four=None,
        selected_model=selected_model,
    )
    has_key = bool(saved.get("encrypted_api_key"))
    connection_status: str = "not_configured"
    model_infos: list[ModelInfo] = []
    discovery_error: Optional[str] = None
    if has_key:
        connection_status = "saved_unverified"
        try:
            plain_key = encryption.decrypt_api_key(saved["encrypted_api_key"])
            model_infos, _, discovery_error = await _safe_discover_models(gemini, plain_key)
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
        available_models=[m.id for m in model_infos],
        models=model_infos,
        discovery_error=discovery_error,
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
        selected_model=selected_model or None,
        available_models=[],
        models=[],
        connection_status="not_configured",
        updated_at=record.get("updated_at") if record else None,
    )
