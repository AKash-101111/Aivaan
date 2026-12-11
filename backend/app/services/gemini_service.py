import asyncio
import hashlib
import logging
import random
import threading
import time
from typing import Any, AsyncIterator, Optional

import httpx
from google import genai
from google.genai import types
from google.genai.errors import APIError

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import sanitize_log_text

logger = logging.getLogger(__name__)

_NON_TEXT_MODEL_SUBSTRINGS = (
    "embedding",
    "imagen",
    "veo",
    "aqa",
    "bison",
    "gecko",
    "-tts",
    "native-audio",
    "robotics",
    "computer-use",
    "lyria",
)

_MODEL_CACHE_TTL_SECONDS = 600.0
_model_cache: dict[str, tuple[float, list[dict[str, Any]]]] = {}
_model_cache_lock = threading.Lock()

_FALLBACK_ELIGIBLE_ERROR_CODES = {
    "GEMINI_UNAVAILABLE",
    "RATE_LIMITED",
    "GEMINI_TIMEOUT",
    "UNSUPPORTED_MODEL",
}

SYSTEM_INSTRUCTION = (
    "You are Aivaan, a helpful general-purpose knowledge assistant. "
    "Help users learn, explore, understand concepts, write code, solve problems, and brainstorm ideas. "
    "Provide accurate, clear, structured, and useful answers. Use Markdown when appropriate. "
    "Explain complex concepts in simple language when requested. If information is uncertain, "
    "acknowledge the uncertainty. Do not invent facts or claim to have accessed live information "
    "unless such access is actually available."
)

VERIFICATION_PROMPT = "Reply with the word Hello."
VERIFICATION_MAX_OUTPUT_TOKENS = 2048

_SAFETY_FINISH_REASONS = {
    "SAFETY",
    "RECITATION",
    "PROHIBITED_CONTENT",
    "BLOCKLIST",
    "SPII",
    "IMAGE_SAFETY",
}


def _normalize_model_id(name: str) -> str:
    cleaned = name.strip()
    while cleaned.startswith("models/"):
        cleaned = cleaned.removeprefix("models/")
    return cleaned.strip()


def get_fallback_model(
    primary_model: str,
    discovered_models: Optional[list[str]] = None,
    preferred_fallback: Optional[str] = None,
) -> Optional[str]:
    """Return a compatible fallback model from discovered models without forcing legacy 2.5 models."""
    primary = _normalize_model_id(primary_model).lower()
    if preferred_fallback:
        cand = _normalize_model_id(preferred_fallback)
        if cand and cand.lower() != primary:
            return cand
    if not discovered_models:
        return None
    normalized = [_normalize_model_id(m) for m in discovered_models if _normalize_model_id(m)]
    flash_candidates = [
        m for m in normalized if m.lower() != primary and "flash" in m.lower()
    ]
    if flash_candidates:
        # Prefer flash-lite first if present, otherwise first discovered flash model
        flash_lite = [m for m in flash_candidates if "flash-lite" in m.lower()]
        return flash_lite[0] if flash_lite else flash_candidates[0]
    other_candidates = [m for m in normalized if m.lower() != primary]
    return other_candidates[0] if other_candidates else None


def is_fallback_eligible(exc: AppError) -> bool:
    return exc.error_code in _FALLBACK_ELIGIBLE_ERROR_CODES


def _is_compatible_text_model(model_obj: Any) -> bool:
    raw_name = getattr(model_obj, "name", None) or ""
    mid = _normalize_model_id(str(raw_name)).lower()
    if not mid:
        return False
    if any(bad in mid for bad in _NON_TEXT_MODEL_SUBSTRINGS):
        return False
    actions = getattr(model_obj, "supported_actions", None)
    if actions is not None:
        normalized_actions = {str(a).strip() for a in actions}
        if "generateContent" not in normalized_actions:
            return False
    return "gemini" in mid or "gemma" in mid


def pick_default_model(models: list[dict[str, Any]]) -> Optional[str]:
    """Pick a sensible default model from discovered models without forcing 2.5."""
    if not models:
        return None
    ids = [m["id"] for m in models]
    non_25_flash = [
        mid for mid in ids
        if "flash" in mid.lower() and not mid.lower().startswith("gemini-2.5-")
    ]
    if non_25_flash:
        return non_25_flash[0]
    any_flash = [mid for mid in ids if "flash" in mid.lower()]
    if any_flash:
        return any_flash[0]
    return ids[0]


def _enum_name(value: Any) -> str:
    if value is None:
        return ""
    name = getattr(value, "name", None)
    return str(name if name is not None else value).upper()


def _build_thinking_config(model: str) -> Optional[types.ThinkingConfig]:
    mid = _normalize_model_id(model).lower()
    if "gemini-4" in mid or "gemini-3" in mid:
        return types.ThinkingConfig(thinking_level="LOW")
    if "2.5-flash" in mid or "flash-lite" in mid:
        return types.ThinkingConfig(thinking_budget=0)
    return None


def _extract_chunk_text(chunk: Any) -> str:
    """Extract non-thought text from a streaming chunk or response."""
    candidates = getattr(chunk, "candidates", None) or []
    collected: list[str] = []
    for candidate in candidates:
        content = getattr(candidate, "content", None)
        parts = getattr(content, "parts", None) or []
        for part in parts:
            if getattr(part, "thought", False):
                continue
            part_text = getattr(part, "text", None)
            if isinstance(part_text, str) and part_text:
                collected.append(part_text)
        if collected:
            return "".join(collected)

    direct_text = getattr(chunk, "text", None)
    if isinstance(direct_text, str) and direct_text:
        return direct_text
    return ""


def _extract_text_from_response(response: Any) -> str:
    """Extract non-thought text from a google-genai GenerateContentResponse."""
    direct_text = getattr(response, "text", None)
    if isinstance(direct_text, str) and direct_text.strip():
        return direct_text.strip()

    candidates = getattr(response, "candidates", None) or []
    collected: list[str] = []
    for candidate in candidates:
        content = getattr(candidate, "content", None)
        parts = getattr(content, "parts", None) or []
        for part in parts:
            if getattr(part, "thought", False):
                continue
            part_text = getattr(part, "text", None)
            if isinstance(part_text, str) and part_text:
                collected.append(part_text)
        if collected:
            break

    return "".join(collected).strip()


def _raise_for_empty_response(
    last_chunk: Any, context: str = "generation"
) -> None:
    prompt_feedback = getattr(last_chunk, "prompt_feedback", None)
    block_reason = _enum_name(getattr(prompt_feedback, "block_reason", None))
    candidates = getattr(last_chunk, "candidates", None) or []
    first_candidate = candidates[0] if candidates else None
    finish_reason = _enum_name(getattr(first_candidate, "finish_reason", None))
    usage = getattr(last_chunk, "usage_metadata", None)

    logger.warning(
        "Gemini %s returned no text (finish_reason=%s, block_reason=%s, "
        "prompt_tokens=%s, thoughts_tokens=%s, candidates_tokens=%s)",
        context,
        finish_reason or "NONE",
        block_reason or "NONE",
        getattr(usage, "prompt_token_count", None),
        getattr(usage, "thoughts_token_count", None),
        getattr(usage, "candidates_token_count", None),
    )

    if block_reason and block_reason != "BLOCK_REASON_UNSPECIFIED":
        raise AppError(
            status_code=400,
            error_code="CONTENT_BLOCKED",
            message="Gemini blocked the request due to safety or policy filters.",
            retryable=False,
            action="retry",
        )

    if any(reason in finish_reason for reason in _SAFETY_FINISH_REASONS):
        raise AppError(
            status_code=400,
            error_code="CONTENT_BLOCKED",
            message="Gemini blocked the response due to safety or policy filters. Try rephrasing your prompt.",
            retryable=False,
            action="retry",
        )

    if "MAX_TOKENS" in finish_reason:
        raise AppError(
            status_code=502,
            error_code="MAX_TOKENS_EXHAUSTED",
            message="Gemini exhausted its output token budget before producing text. Please try again.",
            retryable=True,
            action="retry",
        )

    raise AppError(
        status_code=502,
        error_code="EMPTY_RESPONSE",
        message="Gemini returned an empty response. Please try again.",
        retryable=True,
        action="retry",
    )


def _extract_text_or_raise(response: Any, context: str = "generation") -> str:
    extracted = _extract_text_from_response(response)
    if extracted:
        return extracted
    _raise_for_empty_response(response, context=context)
    raise AssertionError("Unreachable")


def _map_gemini_error(
    exc: Exception,
    model: Optional[str] = None,
    discovered_models: Optional[list[str]] = None,
) -> AppError:
    if isinstance(exc, AppError):
        if model and is_fallback_eligible(exc) and not exc.fallback_model:
            exc.fallback_model = get_fallback_model(model, discovered_models=discovered_models)
        return exc

    if isinstance(exc, (TimeoutError, asyncio.TimeoutError, httpx.TimeoutException)):
        return AppError(
            status_code=504,
            error_code="GEMINI_TIMEOUT",
            message="The request to Google Gemini timed out. Please try again.",
            detail="504 — Request timed out",
            retryable=True,
            action="retry",
            fallback_model=get_fallback_model(model, discovered_models=discovered_models) if model else None,
        )

    if isinstance(exc, (httpx.ConnectError, httpx.NetworkError, httpx.RemoteProtocolError, ConnectionError)):
        logger.warning(
            "Gemini network error model=%s error=%s",
            model or "unknown",
            sanitize_log_text(str(exc))[:200],
        )
        return AppError(
            status_code=503,
            error_code="GEMINI_CONNECTION_ERROR",
            message="Unable to connect to Gemini due to a network error. Please check your connection and retry.",
            detail="503 — Network connection error",
            retryable=True,
            action="retry",
        )

    if isinstance(exc, APIError):
        code = getattr(exc, "code", None) or 500
        raw_msg = str(exc)
        upper_msg = raw_msg.upper()
        logger.warning(
            "Gemini APIError model=%s code=%s status=%s detail=%s",
            model or "unknown",
            code,
            getattr(exc, "status", None),
            sanitize_log_text(raw_msg)[:300],
        )

        # Temporary service overload / 5xx errors (check BEFORE model-unavailable text matching)
        if code == 503 or "HIGH DEMAND" in upper_msg or "OVERLOADED" in upper_msg:
            return AppError(
                status_code=503,
                error_code="GEMINI_UNAVAILABLE",
                message="Gemini is currently experiencing high demand. Please try again shortly.",
                detail="503 — Service unavailable",
                retryable=True,
                action="retry",
                fallback_model=get_fallback_model(model, discovered_models=discovered_models) if model else None,
            )

        if code in (500, 502, 504):
            return AppError(
                status_code=503,
                error_code="GEMINI_UNAVAILABLE",
                message="Google Gemini service is temporarily unavailable. Please try again.",
                detail=f"{code} — Upstream server error",
                retryable=True,
                action="retry",
                fallback_model=get_fallback_model(model, discovered_models=discovered_models) if model else None,
            )

        # Invalid or expired API key
        if (
            code == 401
            or "API_KEY_INVALID" in upper_msg
            or "API KEY NOT VALID" in upper_msg
            or "API_KEY_EXPIRED" in upper_msg
            or "API KEY EXPIRED" in upper_msg
            or ("INVALID_ARGUMENT" in upper_msg and "API KEY" in upper_msg)
        ):
            return AppError(
                status_code=401,
                error_code="INVALID_API_KEY",
                message="Your Gemini API key is invalid. Please update your API key in Settings.",
                detail=f"{code} — Invalid API key",
                retryable=False,
                action="update_api_key",
            )

        # Billing requirements
        if "BILLING" in upper_msg or "FAILED_PRECONDITION" in upper_msg:
            return AppError(
                status_code=403,
                error_code="BILLING_REQUIRED",
                message="Billing must be enabled on your Google Cloud project to use this Gemini API key.",
                detail=f"{code} — Billing required",
                retryable=False,
                action="update_api_key",
            )

        # Quota exceeded vs Rate limit exceeded
        if code == 429 or "RESOURCE_EXHAUSTED" in upper_msg or "QUOTA" in upper_msg:
            is_hard_quota = (
                "LIMIT: 0" in upper_msg
                or "EXCEEDED YOUR CURRENT QUOTA" in upper_msg
                or "FREE_TIER" in upper_msg
                or "BILLING" in upper_msg
            )
            is_rate_limit = (
                "RATE_LIMIT" in upper_msg
                or "RATE LIMIT" in upper_msg
                or "TOO MANY REQUESTS" in upper_msg
                or "PER MINUTE" in upper_msg
                or "PER_MINUTE" in upper_msg
                or "RPM" in upper_msg
                or "TPM" in upper_msg
                or "CONCURRENT" in upper_msg
            )
            if is_rate_limit and not is_hard_quota:
                return AppError(
                    status_code=429,
                    error_code="RATE_LIMITED",
                    message="Too many requests sent to Gemini. Please wait a moment and try again.",
                    detail="429 — Rate limit exceeded",
                    retryable=True,
                    action="retry",
                    fallback_model=get_fallback_model(model, discovered_models=discovered_models) if model else None,
                )
            return AppError(
                status_code=429,
                error_code="QUOTA_EXCEEDED",
                message="Your Gemini API quota has been exceeded. Please check your usage limits or try again later.",
                detail="429 — Resource exhausted",
                retryable=True,
                action="update_api_key",
            )

        # Unsupported or unavailable model (404 / 400 model not found, never 503)
        if (
            code == 404
            or (
                "MODEL" in upper_msg
                and (
                    "NOT_FOUND" in upper_msg
                    or "NOT FOUND" in upper_msg
                    or "NOT SUPPORTED" in upper_msg
                    or "DEPRECATED" in upper_msg
                    or "NO LONGER AVAILABLE" in upper_msg
                )
            )
        ):
            return AppError(
                status_code=400,
                error_code="UNSUPPORTED_MODEL",
                message="The selected Gemini model is unavailable or unsupported for this API key.",
                detail=f"{code} — Unsupported model",
                retryable=False,
                action="change_model",
                fallback_model=get_fallback_model(model, discovered_models=discovered_models) if model else None,
            )

        # Permission denied
        if code == 403 or "PERMISSION_DENIED" in upper_msg:
            return AppError(
                status_code=403,
                error_code="PERMISSION_DENIED",
                message="Permission denied for this Gemini API key. Verify your key permissions in Google AI Studio.",
                detail="403 — Permission denied",
                retryable=False,
                action="update_api_key",
            )

        return AppError(
            status_code=502,
            error_code="GEMINI_ERROR",
            message="Gemini could not complete the request. Please try again.",
            detail=f"{code} — Upstream API error",
            retryable=True,
            action="retry",
        )

    logger.warning(
        "Gemini unexpected error model=%s error=%s",
        model or "unknown",
        sanitize_log_text(str(exc))[:200],
    )
    return AppError(
        status_code=503,
        error_code="GEMINI_CONNECTION_ERROR",
        message="Unable to connect to Gemini. Please check your connection and retry.",
        retryable=True,
        action="retry",
    )


class GeminiService:
    """Service encapsulating all Google Gemini API interactions via google-genai."""

    def _build_client(self, api_key: str) -> genai.Client:
        settings = get_settings()
        timeout_ms = int(settings.gemini_timeout_seconds * 1000)
        http_opts_kwargs: dict[str, Any] = {"timeout": timeout_ms}
        if settings.gemini_api_version:
            http_opts_kwargs["api_version"] = settings.gemini_api_version
        return genai.Client(
            api_key=api_key.strip(),
            http_options=types.HttpOptions(**http_opts_kwargs),
        )

    def _api_key_cache_key(self, api_key: str) -> str:
        return hashlib.sha256(api_key.strip().encode("utf-8")).hexdigest()

    def get_cached_model_ids(self, api_key: str) -> list[str]:
        cache_key = self._api_key_cache_key(api_key)
        with _model_cache_lock:
            entry = _model_cache.get(cache_key)
            if not entry:
                return []
            ts, models = entry
            if (time.monotonic() - ts) > _MODEL_CACHE_TTL_SECONDS:
                _model_cache.pop(cache_key, None)
                return []
            return [m["id"] for m in models]

    def _list_available_models_sync(
        self, api_key: str, force_refresh: bool = False
    ) -> list[dict[str, Any]]:
        cache_key = self._api_key_cache_key(api_key)
        if not force_refresh:
            with _model_cache_lock:
                entry = _model_cache.get(cache_key)
                if entry and (time.monotonic() - entry[0]) <= _MODEL_CACHE_TTL_SECONDS:
                    return list(entry[1])

        client = self._build_client(api_key)
        t0 = time.perf_counter()
        discovered: list[dict[str, Any]] = []
        seen: set[str] = set()
        for m in client.models.list():
            if not _is_compatible_text_model(m):
                continue
            mid = _normalize_model_id(str(getattr(m, "name", "") or ""))
            if not mid or mid in seen:
                continue
            seen.add(mid)
            discovered.append(
                {
                    "id": mid,
                    "display_name": getattr(m, "display_name", None) or mid,
                    "description": getattr(m, "description", None),
                    "input_token_limit": getattr(m, "input_token_limit", None),
                    "output_token_limit": getattr(m, "output_token_limit", None),
                }
            )
        duration_ms = (time.perf_counter() - t0) * 1000
        logger.info(
            "gemini_models_list count=%d force_refresh=%s duration_ms=%.1f",
            len(discovered),
            force_refresh,
            duration_ms,
        )
        with _model_cache_lock:
            _model_cache[cache_key] = (time.monotonic(), discovered)
        return list(discovered)

    async def list_available_models(
        self, api_key: str, force_refresh: bool = False
    ) -> list[dict[str, Any]]:
        settings = get_settings()
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(self._list_available_models_sync, api_key, force_refresh),
                timeout=settings.gemini_timeout_seconds + 5.0,
            )
        except Exception as exc:
            raise _map_gemini_error(exc) from exc

    def _build_chat_contents_and_config(
        self,
        model: str,
        history: list[dict[str, str]],
        preferred_language: str,
        max_output_tokens: int,
        use_thinking_config: bool = True,
    ) -> tuple[list[types.Content], types.GenerateContentConfig]:
        system_instruction = SYSTEM_INSTRUCTION
        if preferred_language and preferred_language.lower() != "english":
            system_instruction += (
                f" Respond in {preferred_language} unless the user asks for another language."
            )

        contents: list[types.Content] = []
        for msg in history:
            role = "user" if msg["role"] == "user" else "model"
            contents.append(
                types.Content(
                    role=role,
                    parts=[types.Part.from_text(text=msg["content"])],
                )
            )

        thinking_cfg = _build_thinking_config(model) if use_thinking_config else None
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            max_output_tokens=max_output_tokens,
            thinking_config=thinking_cfg,
        )
        return contents, config

    def _is_transient_error(self, exc: Exception) -> bool:
        if isinstance(exc, AppError):
            return False
        if isinstance(
            exc,
            (
                TimeoutError,
                asyncio.TimeoutError,
                httpx.TimeoutException,
                httpx.ConnectError,
                httpx.NetworkError,
                httpx.RemoteProtocolError,
                ConnectionError,
            ),
        ):
            return True
        if isinstance(exc, APIError):
            code = getattr(exc, "code", None)
            if code in (500, 502, 503, 504):
                return True
            if code == 429:
                mapped = _map_gemini_error(exc)
                return mapped.error_code == "RATE_LIMITED"
        return False

    def _backoff_delay(self, attempt: int) -> float:
        return min(8.0, 0.75 * (2**attempt)) + random.uniform(0.0, 0.35)

    def _call_with_transient_retry(
        self,
        fn: Any,
        *,
        model: str = "unknown",
        context: str = "generation",
        cancel_event: Optional[threading.Event] = None,
    ) -> Any:
        """Execute a synchronous Gemini SDK call with bounded exponential-backoff retries."""
        settings = get_settings()
        max_attempts = 1 + max(0, settings.gemini_max_retries)
        last_exc: Exception | None = None

        for attempt in range(max_attempts):
            if cancel_event and cancel_event.is_set():
                raise TimeoutError("Gemini request cancelled due to timeout.")
            t0 = time.perf_counter()
            try:
                result = fn()
                duration_ms = (time.perf_counter() - t0) * 1000
                logger.info(
                    "gemini_call context=%s model=%s attempt=%d/%d status=200 duration_ms=%.1f",
                    context,
                    model,
                    attempt + 1,
                    max_attempts,
                    duration_ms,
                )
                return result
            except Exception as exc:
                duration_ms = (time.perf_counter() - t0) * 1000
                last_exc = exc
                upstream_status = getattr(exc, "code", None) or type(exc).__name__
                transient = self._is_transient_error(exc)
                logger.warning(
                    "gemini_call_error context=%s model=%s attempt=%d/%d upstream_status=%s transient=%s duration_ms=%.1f",
                    context,
                    model,
                    attempt + 1,
                    max_attempts,
                    upstream_status,
                    transient,
                    duration_ms,
                )
                if transient and attempt < max_attempts - 1:
                    delay = self._backoff_delay(attempt)
                    if cancel_event:
                        if cancel_event.wait(delay):
                            raise TimeoutError("Gemini request cancelled during backoff.")
                    else:
                        time.sleep(delay)
                    continue
                raise

        assert last_exc is not None
        raise last_exc

    def _outer_timeout_seconds(self) -> float:
        settings = get_settings()
        max_attempts = 1 + max(0, settings.gemini_max_retries)
        backoff_budget = sum(min(8.0, 0.75 * (2**i)) + 0.35 for i in range(max(0, max_attempts - 1)))
        return (settings.gemini_timeout_seconds * max_attempts) + backoff_budget + 5.0

    def _verify_model_sync(
        self,
        api_key: str,
        model: str,
    ) -> None:
        """Validate generation access with a single minimal generation request (no retries)."""
        client = self._build_client(api_key)
        normalized_model = _normalize_model_id(model)
        thinking_cfg = _build_thinking_config(normalized_model)
        t0 = time.perf_counter()
        try:
            response = client.models.generate_content(
                model=normalized_model,
                contents=VERIFICATION_PROMPT,
                config=types.GenerateContentConfig(
                    max_output_tokens=VERIFICATION_MAX_OUTPUT_TOKENS,
                    thinking_config=thinking_cfg,
                ),
            )
        except APIError as exc:
            if getattr(exc, "code", None) == 400 and "THINKING" in str(exc).upper():
                response = client.models.generate_content(
                    model=normalized_model,
                    contents=VERIFICATION_PROMPT,
                    config=types.GenerateContentConfig(
                        max_output_tokens=VERIFICATION_MAX_OUTPUT_TOKENS,
                    ),
                )
            else:
                duration_ms = (time.perf_counter() - t0) * 1000
                logger.warning(
                    "gemini_verify_error model=%s status=%s duration_ms=%.1f",
                    normalized_model,
                    getattr(exc, "code", None),
                    duration_ms,
                )
                raise
        duration_ms = (time.perf_counter() - t0) * 1000
        logger.info(
            "gemini_verify model=%s status=200 duration_ms=%.1f",
            normalized_model,
            duration_ms,
        )
        _extract_text_or_raise(response, context="verification")

    async def verify_model_generation(self, api_key: str, model: str) -> None:
        settings = get_settings()
        normalized_model = _normalize_model_id(model)
        try:
            await asyncio.wait_for(
                asyncio.to_thread(self._verify_model_sync, api_key, normalized_model),
                timeout=settings.gemini_timeout_seconds + 5.0,
            )
        except Exception as exc:
            raise _map_gemini_error(
                exc,
                model=normalized_model,
                discovered_models=self.get_cached_model_ids(api_key),
            ) from exc

    def _generate_sync(
        self,
        api_key: str,
        model: str,
        history: list[dict[str, str]],
        preferred_language: str,
        max_output_tokens: int,
        cancel_event: Optional[threading.Event] = None,
    ) -> str:
        client = self._build_client(api_key)
        normalized_model = _normalize_model_id(model)
        contents, config = self._build_chat_contents_and_config(
            normalized_model, history, preferred_language, max_output_tokens, use_thinking_config=True
        )
        try:
            response = self._call_with_transient_retry(
                lambda: client.models.generate_content(
                    model=normalized_model,
                    contents=contents,
                    config=config,
                ),
                model=normalized_model,
                context="chat_sync",
                cancel_event=cancel_event,
            )
        except APIError as exc:
            if getattr(exc, "code", None) == 400 and "THINKING" in str(exc).upper():
                contents_fb, config_fb = self._build_chat_contents_and_config(
                    normalized_model, history, preferred_language, max_output_tokens, use_thinking_config=False
                )
                response = self._call_with_transient_retry(
                    lambda: client.models.generate_content(
                        model=normalized_model,
                        contents=contents_fb,
                        config=config_fb,
                    ),
                    model=normalized_model,
                    context="chat_sync_no_thinking",
                    cancel_event=cancel_event,
                )
            else:
                raise
        return _extract_text_or_raise(response, context="chat")

    async def generate_response(
        self,
        api_key: str,
        model: str,
        history: list[dict[str, str]],
        preferred_language: str = "English",
    ) -> str:
        settings = get_settings()
        normalized_model = _normalize_model_id(model)
        trimmed_history = history[-settings.max_context_messages :]
        cancel_event = threading.Event()
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(
                    self._generate_sync,
                    api_key,
                    normalized_model,
                    trimmed_history,
                    preferred_language,
                    settings.gemini_max_output_tokens,
                    cancel_event,
                ),
                timeout=self._outer_timeout_seconds(),
            )
        except Exception as exc:
            cancel_event.set()
            raise _map_gemini_error(
                exc,
                model=normalized_model,
                discovered_models=self.get_cached_model_ids(api_key),
            ) from exc

    async def generate_response_stream(
        self,
        api_key: str,
        model: str,
        history: list[dict[str, str]],
        preferred_language: str = "English",
    ) -> AsyncIterator[str]:
        """Stream non-thought text chunks from Gemini without blocking the event loop."""
        settings = get_settings()
        trimmed_history = history[-settings.max_context_messages :]
        normalized_model = _normalize_model_id(model)
        max_attempts = 1 + max(0, settings.gemini_max_retries)
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[tuple[str, Any]] = asyncio.Queue()
        cancel_event = threading.Event()

        def worker() -> None:
            client = self._build_client(api_key)
            cached_models = self.get_cached_model_ids(api_key)
            use_thinking = True
            emitted_any = False
            last_chunk: Any = None

            for attempt in range(max_attempts):
                if cancel_event.is_set():
                    return
                t0 = time.perf_counter()
                contents, config = self._build_chat_contents_and_config(
                    normalized_model,
                    trimmed_history,
                    preferred_language,
                    settings.gemini_max_output_tokens,
                    use_thinking_config=use_thinking,
                )
                try:
                    stream = client.models.generate_content_stream(
                        model=normalized_model,
                        contents=contents,
                        config=config,
                    )
                    for chunk in stream:
                        if cancel_event.is_set():
                            return
                        last_chunk = chunk
                        text = _extract_chunk_text(chunk)
                        if text:
                            emitted_any = True
                            loop.call_soon_threadsafe(queue.put_nowait, ("chunk", text))

                    if not emitted_any:
                        _raise_for_empty_response(last_chunk, context="chat_stream")
                    duration_ms = (time.perf_counter() - t0) * 1000
                    logger.info(
                        "gemini_stream context=chat_stream model=%s attempt=%d/%d status=200 duration_ms=%.1f",
                        normalized_model,
                        attempt + 1,
                        max_attempts,
                        duration_ms,
                    )
                    loop.call_soon_threadsafe(queue.put_nowait, ("done", None))
                    return
                except APIError as exc:
                    duration_ms = (time.perf_counter() - t0) * 1000
                    code = getattr(exc, "code", None)
                    if code == 400 and use_thinking and "THINKING" in str(exc).upper() and not emitted_any:
                        use_thinking = False
                        continue
                    transient = self._is_transient_error(exc)
                    logger.warning(
                        "gemini_stream_error context=chat_stream model=%s attempt=%d/%d upstream_status=%s transient=%s emitted=%s duration_ms=%.1f",
                        normalized_model,
                        attempt + 1,
                        max_attempts,
                        code,
                        transient,
                        emitted_any,
                        duration_ms,
                    )
                    if transient and attempt < max_attempts - 1 and not emitted_any:
                        if cancel_event.wait(self._backoff_delay(attempt)):
                            return
                        continue
                    loop.call_soon_threadsafe(
                        queue.put_nowait,
                        ("error", _map_gemini_error(exc, model=normalized_model, discovered_models=cached_models)),
                    )
                    return
                except AppError as exc:
                    loop.call_soon_threadsafe(
                        queue.put_nowait,
                        ("error", _map_gemini_error(exc, model=normalized_model, discovered_models=cached_models)),
                    )
                    return
                except Exception as exc:
                    duration_ms = (time.perf_counter() - t0) * 1000
                    transient = self._is_transient_error(exc)
                    logger.warning(
                        "gemini_stream_error context=chat_stream model=%s attempt=%d/%d upstream_status=%s transient=%s emitted=%s duration_ms=%.1f",
                        normalized_model,
                        attempt + 1,
                        max_attempts,
                        type(exc).__name__,
                        transient,
                        emitted_any,
                        duration_ms,
                    )
                    if transient and attempt < max_attempts - 1 and not emitted_any:
                        if cancel_event.wait(self._backoff_delay(attempt)):
                            return
                        continue
                    loop.call_soon_threadsafe(
                        queue.put_nowait,
                        ("error", _map_gemini_error(exc, model=normalized_model, discovered_models=cached_models)),
                    )
                    return

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()

        per_event_timeout = settings.gemini_timeout_seconds + 15.0
        try:
            while True:
                try:
                    kind, payload = await asyncio.wait_for(queue.get(), timeout=per_event_timeout)
                except asyncio.TimeoutError as exc:
                    cancel_event.set()
                    raise _map_gemini_error(
                        exc,
                        model=normalized_model,
                        discovered_models=self.get_cached_model_ids(api_key),
                    ) from exc

                if kind == "chunk":
                    yield payload
                elif kind == "done":
                    return
                elif kind == "error":
                    raise payload
        finally:
            cancel_event.set()
