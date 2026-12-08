import asyncio
from datetime import datetime, timezone
import json
import logging
import time
import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import rate_limiter
from app.dependencies.auth import AuthenticatedUser, get_current_user
from app.schemas.models import MessageResponse, SendMessageRequest, SendMessageResponse
from app.services.database_service import DatabaseService
from app.services.encryption_service import EncryptionService
from app.services.gemini_service import GeminiService, _normalize_model_id

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/chats/{chat_id}/messages", tags=["Messages"])


def get_db() -> DatabaseService:
    return DatabaseService()


def get_encryption() -> EncryptionService:
    return EncryptionService(get_settings().api_key_encryption_secret)


def get_gemini() -> GeminiService:
    return GeminiService()


def _derive_chat_title(first_message: str) -> str:
    cleaned = " ".join(first_message.strip().split())
    if len(cleaned) <= 52:
        return cleaned or "New chat"
    return cleaned[:49].rstrip() + "..."


def _extract_gemini_config(
    api_settings: dict | None,
    profile: dict,
    encryption: EncryptionService,
) -> tuple[str, str, str]:
    if not api_settings or not api_settings.get("encrypted_api_key"):
        raise AppError(
            status_code=400,
            error_code="MISSING_API_KEY",
            message="No Gemini API key is configured. Please add your API key in Settings → API Integration.",
            action="configure_api_key",
        )
    api_key = encryption.decrypt_api_key(api_settings["encrypted_api_key"])
    model = _normalize_model_id(get_settings().gemini_model)
    preferred_language = profile.get("preferred_language") or "English"
    return api_key, model, preferred_language


def _sse_event(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


@router.get("", response_model=list[MessageResponse])
async def list_messages(
    chat_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db: DatabaseService = Depends(get_db),
) -> list[MessageResponse]:
    if chat_id == "temporary":
        return []
    messages = await asyncio.to_thread(db.list_messages, user.id, chat_id)
    return [MessageResponse(**m) for m in messages]


@router.post("/stream")
async def send_message_stream(
    chat_id: str,
    body: SendMessageRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db: DatabaseService = Depends(get_db),
    encryption: EncryptionService = Depends(get_encryption),
    gemini: GeminiService = Depends(get_gemini),
) -> StreamingResponse:
    rate_limiter.check(user.id)
    content = body.content.strip()
    if not content:
        raise AppError(
            status_code=400,
            error_code="VALIDATION_ERROR",
            message="Message cannot be empty.",
        )

    t_start = time.perf_counter()

    if chat_id == "temporary":
        api_settings, profile = await asyncio.gather(
            asyncio.to_thread(db.get_api_settings, user.id),
            asyncio.to_thread(db.get_or_create_profile, user.id, user.full_name, user.avatar_url),
        )
        db_fetch_ms = (time.perf_counter() - t_start) * 1000
        api_key, model, preferred_language = _extract_gemini_config(
            api_settings, profile, encryption
        )
        history = [
            {"role": m.role, "content": m.content}
            for m in (body.context_messages or [])
        ]
        history.append({"role": "user", "content": content})
        user_msg = MessageResponse(
            id=str(uuid.uuid4()),
            session_id="temporary",
            role="user",
            content=content,
            model=None,
            status="completed",
            created_at=datetime.now(timezone.utc),
        )
        new_title = _derive_chat_title(content)

        async def temp_event_generator():
            yield _sse_event(
                "meta",
                {"user_message": user_msg.model_dump(mode="json"), "chat_title": new_title},
            )
            chunks: list[str] = []
            t_gem_start = time.perf_counter()
            ttft_ms: float | None = None
            try:
                async for chunk in gemini.generate_response_stream(
                    api_key=api_key,
                    model=model,
                    history=history,
                    preferred_language=preferred_language,
                ):
                    if ttft_ms is None:
                        ttft_ms = (time.perf_counter() - t_gem_start) * 1000
                    chunks.append(chunk)
                    yield _sse_event("chunk", {"text": chunk})

                gem_total_ms = (time.perf_counter() - t_gem_start) * 1000
                logger.info(
                    "chat_stream temporary model=%s db_fetch_ms=%.1f ttft_ms=%.1f gemini_total_ms=%.1f",
                    model,
                    db_fetch_ms,
                    ttft_ms or gem_total_ms,
                    gem_total_ms,
                )
                assistant_msg = MessageResponse(
                    id=str(uuid.uuid4()),
                    session_id="temporary",
                    role="assistant",
                    content="".join(chunks).strip(),
                    model=model,
                    status="completed",
                    created_at=datetime.now(timezone.utc),
                )
                yield _sse_event(
                    "done", {"assistant_message": assistant_msg.model_dump(mode="json")}
                )
            except AppError as exc:
                yield _sse_event(
                    "error",
                    {
                        "error": {
                            "code": exc.error_code,
                            "message": exc.message,
                            "detail": exc.detail,
                            "retryable": exc.retryable,
                            "action": exc.action,
                        }
                    },
                )

        return StreamingResponse(temp_event_generator(), media_type="text/event-stream")

    # Persistent chat: run initial DB reads concurrently
    api_settings, profile, session, existing_messages = await asyncio.gather(
        asyncio.to_thread(db.get_api_settings, user.id),
        asyncio.to_thread(db.get_or_create_profile, user.id, user.full_name, user.avatar_url),
        asyncio.to_thread(db.get_chat_session, user.id, chat_id),
        asyncio.to_thread(db.list_messages, user.id, chat_id, False),
    )
    db_fetch_ms = (time.perf_counter() - t_start) * 1000
    api_key, model, preferred_language = _extract_gemini_config(
        api_settings, profile, encryption
    )

    user_msg_record = await asyncio.to_thread(
        db.create_message,
        user.id,
        chat_id,
        "user",
        content,
        None,
        "completed",
        False,
        False,
    )
    user_msg = MessageResponse(**user_msg_record)

    new_title: str | None = None
    if session.get("title") == "New chat" and not existing_messages:
        new_title = _derive_chat_title(content)
        await asyncio.to_thread(db.update_chat_session, user.id, chat_id, new_title)

    history = [
        {"role": m["role"], "content": m["content"]}
        for m in existing_messages
        if m.get("status") == "completed"
    ]
    history.append({"role": "user", "content": content})

    async def persistent_event_generator():
        yield _sse_event(
            "meta",
            {"user_message": user_msg.model_dump(mode="json"), "chat_title": new_title},
        )
        chunks: list[str] = []
        t_gem_start = time.perf_counter()
        ttft_ms: float | None = None
        try:
            async for chunk in gemini.generate_response_stream(
                api_key=api_key,
                model=model,
                history=history,
                preferred_language=preferred_language,
            ):
                if ttft_ms is None:
                    ttft_ms = (time.perf_counter() - t_gem_start) * 1000
                chunks.append(chunk)
                yield _sse_event("chunk", {"text": chunk})

            gem_total_ms = (time.perf_counter() - t_gem_start) * 1000
            t_save = time.perf_counter()
            assistant_msg_record = await asyncio.to_thread(
                db.create_message,
                user.id,
                chat_id,
                "assistant",
                "".join(chunks).strip(),
                model,
                "completed",
                False,
                True,
            )
            db_save_ms = (time.perf_counter() - t_save) * 1000
            logger.info(
                "chat_stream model=%s db_fetch_ms=%.1f ttft_ms=%.1f gemini_total_ms=%.1f db_save_ms=%.1f",
                model,
                db_fetch_ms,
                ttft_ms or gem_total_ms,
                gem_total_ms,
                db_save_ms,
            )
            assistant_msg = MessageResponse(**assistant_msg_record)
            yield _sse_event(
                "done", {"assistant_message": assistant_msg.model_dump(mode="json")}
            )
        except AppError as exc:
            err_record = await asyncio.to_thread(
                db.create_message,
                user.id,
                chat_id,
                "assistant",
                exc.message,
                model,
                "error",
                False,
                True,
            )
            assistant_err = MessageResponse(**err_record)
            yield _sse_event(
                "error",
                {
                    "error": {
                        "code": exc.error_code,
                        "message": exc.message,
                        "detail": exc.detail,
                        "retryable": exc.retryable,
                        "action": exc.action,
                    },
                    "assistant_message": assistant_err.model_dump(mode="json"),
                },
            )

    return StreamingResponse(persistent_event_generator(), media_type="text/event-stream")


@router.post("", response_model=SendMessageResponse)
async def send_message(
    chat_id: str,
    body: SendMessageRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db: DatabaseService = Depends(get_db),
    encryption: EncryptionService = Depends(get_encryption),
    gemini: GeminiService = Depends(get_gemini),
) -> SendMessageResponse:
    rate_limiter.check(user.id)
    content = body.content.strip()
    if not content:
        raise AppError(
            status_code=400,
            error_code="VALIDATION_ERROR",
            message="Message cannot be empty.",
        )

    t_start = time.perf_counter()

    # Temporary (non-persistent) mode when user disabled chat history
    if chat_id == "temporary":
        api_settings, profile = await asyncio.gather(
            asyncio.to_thread(db.get_api_settings, user.id),
            asyncio.to_thread(db.get_or_create_profile, user.id, user.full_name, user.avatar_url),
        )
        api_key, model, preferred_language = _extract_gemini_config(
            api_settings, profile, encryption
        )
        now = datetime.now(timezone.utc)
        history = [
            {"role": m.role, "content": m.content}
            for m in (body.context_messages or [])
        ]
        history.append({"role": "user", "content": content})
        reply_text = await gemini.generate_response(
            api_key=api_key,
            model=model,
            history=history,
            preferred_language=preferred_language,
        )
        user_msg = MessageResponse(
            id=str(uuid.uuid4()),
            session_id="temporary",
            role="user",
            content=content,
            model=None,
            status="completed",
            created_at=now,
        )
        assistant_msg = MessageResponse(
            id=str(uuid.uuid4()),
            session_id="temporary",
            role="assistant",
            content=reply_text,
            model=model,
            status="completed",
            created_at=datetime.now(timezone.utc),
        )
        return SendMessageResponse(
            user_message=user_msg,
            assistant_message=assistant_msg,
            chat_title=_derive_chat_title(content),
        )

    api_settings, profile, session, existing_messages = await asyncio.gather(
        asyncio.to_thread(db.get_api_settings, user.id),
        asyncio.to_thread(db.get_or_create_profile, user.id, user.full_name, user.avatar_url),
        asyncio.to_thread(db.get_chat_session, user.id, chat_id),
        asyncio.to_thread(db.list_messages, user.id, chat_id, False),
    )
    db_fetch_ms = (time.perf_counter() - t_start) * 1000
    api_key, model, preferred_language = _extract_gemini_config(
        api_settings, profile, encryption
    )

    user_msg_record = await asyncio.to_thread(
        db.create_message,
        user.id,
        chat_id,
        "user",
        content,
        None,
        "completed",
        False,
        False,
    )

    new_title: str | None = None
    if session.get("title") == "New chat" and not existing_messages:
        new_title = _derive_chat_title(content)
        await asyncio.to_thread(db.update_chat_session, user.id, chat_id, new_title)

    history = [
        {"role": m["role"], "content": m["content"]}
        for m in existing_messages
        if m.get("status") == "completed"
    ]
    history.append({"role": "user", "content": content})

    t_gem = time.perf_counter()
    try:
        reply_text = await gemini.generate_response(
            api_key=api_key,
            model=model,
            history=history,
            preferred_language=preferred_language,
        )
    except AppError as exc:
        await asyncio.to_thread(
            db.create_message,
            user.id,
            chat_id,
            "assistant",
            exc.message,
            model,
            "error",
            False,
            True,
        )
        raise

    gem_ms = (time.perf_counter() - t_gem) * 1000
    assistant_msg_record = await asyncio.to_thread(
        db.create_message,
        user.id,
        chat_id,
        "assistant",
        reply_text,
        model,
        "completed",
        False,
        True,
    )
    logger.info(
        "chat_sync model=%s db_fetch_ms=%.1f gemini_ms=%.1f",
        model,
        db_fetch_ms,
        gem_ms,
    )

    return SendMessageResponse(
        user_message=MessageResponse(**user_msg_record),
        assistant_message=MessageResponse(**assistant_msg_record),
        chat_title=new_title,
    )


@router.post("/{message_id}/retry", response_model=MessageResponse)
async def retry_message(
    chat_id: str,
    message_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db: DatabaseService = Depends(get_db),
    encryption: EncryptionService = Depends(get_encryption),
    gemini: GeminiService = Depends(get_gemini),
) -> MessageResponse:
    rate_limiter.check(user.id)
    target, all_messages, api_settings, profile = await asyncio.gather(
        asyncio.to_thread(db.get_message, user.id, chat_id, message_id),
        asyncio.to_thread(db.list_messages, user.id, chat_id, False),
        asyncio.to_thread(db.get_api_settings, user.id),
        asyncio.to_thread(db.get_or_create_profile, user.id, user.full_name, user.avatar_url),
    )
    if target["role"] != "assistant":
        raise AppError(
            status_code=400,
            error_code="INVALID_RETRY_TARGET",
            message="Only assistant messages can be retried.",
        )

    history: list[dict[str, str]] = []
    for msg in all_messages:
        if msg["id"] == message_id:
            break
        if msg.get("status") == "completed":
            history.append({"role": msg["role"], "content": msg["content"]})

    if not history or history[-1]["role"] != "user":
        raise AppError(
            status_code=400,
            error_code="NO_USER_PROMPT",
            message="Could not find the preceding user prompt to retry.",
        )

    api_key, model, preferred_language = _extract_gemini_config(
        api_settings, profile, encryption
    )
    reply_text = await gemini.generate_response(
        api_key=api_key,
        model=model,
        history=history,
        preferred_language=preferred_language,
    )

    updated = await asyncio.to_thread(
        db.update_message,
        user.id,
        chat_id,
        message_id,
        reply_text,
        model,
        "completed",
    )
    return MessageResponse(**updated)


@router.post("/{message_id}/regenerate", response_model=MessageResponse)
async def regenerate_message(
    chat_id: str,
    message_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db: DatabaseService = Depends(get_db),
    encryption: EncryptionService = Depends(get_encryption),
    gemini: GeminiService = Depends(get_gemini),
) -> MessageResponse:
    return await retry_message(
        chat_id=chat_id,
        message_id=message_id,
        user=user,
        db=db,
        encryption=encryption,
        gemini=gemini,
    )
