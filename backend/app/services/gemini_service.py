import asyncio
import logging
import threading
import time
from typing import Any, AsyncIterator, Optional

from google import genai
from google.genai import types
from google.genai.errors import APIError

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import sanitize_log_text

logger = logging.getLogger(__name__)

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


def _enum_name(value: Any) -> str:
    if value is None:
        return ""
    name = getattr(value, "name", None)
    return str(name if name is not None else value).upper()


def _build_thinking_config(model: str) -> Optional[types.ThinkingConfig]:
    mid = _normalize_model_id(model).lower()
    if "2.5-flash" in mid or "flash-lite" in mid:
        return types.ThinkingConfig(thinking_budget=0)
    if "gemini-4" in mid or "gemini-3" in mid:
        return types.ThinkingConfig(thinking_level="LOW")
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


def _map_gemini_error(exc: Exception) -> AppError:
    if isinstance(exc, AppError):
        return exc

    if isinstance(exc, (TimeoutError, asyncio.TimeoutError)):
        return AppError(
            status_code=504,
            error_code="GEMINI_TIMEOUT",
            message="The request to Google Gemini timed out. Please try again.",
            retryable=True,
            action="retry",
        )

    if isinstance(exc, APIError):
        code = getattr(exc, "code", None) or 500
        raw_msg = str(exc)
        upper_msg = raw_msg.upper()
        logger.warning(
            "Gemini APIError code=%s status=%s detail=%s",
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
            )

        if code in (500, 502, 504):
            return AppError(
                status_code=503,
                error_code="GEMINI_UNAVAILABLE",
                message="Google Gemini service is temporarily unavailable. Please try again.",
                retryable=True,
                action="retry",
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
                retryable=False,
                action="update_api_key",
            )

        # Billing requirements
        if "BILLING" in upper_msg or "FAILED_PRECONDITION" in upper_msg:
            return AppError(
                status_code=403,
                error_code="BILLING_REQUIRED",
                message="Billing must be enabled on your Google Cloud project to use this Gemini API key.",
                retryable=False,
                action="update_api_key",
            )

        # Quota exceeded vs Rate limit exceeded
        if code == 429 or "RESOURCE_EXHAUSTED" in upper_msg or "QUOTA" in upper_msg:
            if ("RATE_LIMIT" in upper_msg or "TOO MANY REQUESTS" in upper_msg) and "QUOTA" not in upper_msg:
                return AppError(
                    status_code=429,
                    error_code="RATE_LIMITED",
                    message="Too many requests. Please wait and try again.",
                    detail="429 — Rate limit exceeded",
                    retryable=True,
                    action="retry",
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
                )
            )
        ):
            return AppError(
                status_code=400,
                error_code="UNSUPPORTED_MODEL",
                message="The configured Gemini model is currently unavailable for this API key.",
                retryable=False,
                action="update_api_key",
            )

        # Permission denied
        if code == 403 or "PERMISSION_DENIED" in upper_msg:
            return AppError(
                status_code=403,
                error_code="PERMISSION_DENIED",
                message="Permission denied for this Gemini API key. Verify your key permissions in Google AI Studio.",
                retryable=False,
                action="update_api_key",
            )

        return AppError(
            status_code=502,
            error_code="GEMINI_ERROR",
            message="Gemini could not complete the request. Please try again.",
            retryable=True,
            action="retry",
        )

    logger.warning("Gemini connection/unexpected error: %s", sanitize_log_text(str(exc))[:200])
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
        return genai.Client(
            api_key=api_key.strip(),
            http_options=types.HttpOptions(timeout=timeout_ms),
        )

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

    def _call_with_transient_retry(self, fn: Any) -> Any:
        """Execute a synchronous Gemini SDK call with up to 3 attempts on 5xx/network errors."""
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                return fn()
            except APIError as exc:
                code = getattr(exc, "code", None)
                last_exc = exc
                if code in (500, 502, 503, 504) and attempt < 2:
                    time.sleep(1.0 * (2**attempt))
                    continue
                raise
            except AppError:
                raise
            except Exception as exc:
                last_exc = exc
                if attempt < 2:
                    time.sleep(1.0 * (2**attempt))
                    continue
                raise

        assert last_exc is not None
        raise last_exc

    def _verify_model_sync(self, api_key: str, model: str) -> None:
        client = self._build_client(api_key)
        normalized_model = _normalize_model_id(model)
        thinking_cfg = _build_thinking_config(normalized_model)
        response = self._call_with_transient_retry(
            lambda: client.models.generate_content(
                model=normalized_model,
                contents=VERIFICATION_PROMPT,
                config=types.GenerateContentConfig(
                    max_output_tokens=VERIFICATION_MAX_OUTPUT_TOKENS,
                    thinking_config=thinking_cfg,
                ),
            )
        )
        _extract_text_or_raise(response, context="verification")

    async def verify_model_generation(self, api_key: str, model: str) -> None:
        settings = get_settings()
        try:
            await asyncio.wait_for(
                asyncio.to_thread(self._verify_model_sync, api_key, model),
                timeout=settings.gemini_timeout_seconds + 5.0,
            )
        except Exception as exc:
            raise _map_gemini_error(exc) from exc

    def _generate_sync(
        self,
        api_key: str,
        model: str,
        history: list[dict[str, str]],
        preferred_language: str,
        max_output_tokens: int,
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
                )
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
                    )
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
        trimmed_history = history[-settings.max_context_messages :]
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(
                    self._generate_sync,
                    api_key,
                    model,
                    trimmed_history,
                    preferred_language,
                    settings.gemini_max_output_tokens,
                ),
                timeout=settings.gemini_timeout_seconds + 5.0,
            )
        except Exception as exc:
            raise _map_gemini_error(exc) from exc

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
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[tuple[str, Any]] = asyncio.Queue()

        def worker() -> None:
            client = self._build_client(api_key)
            use_thinking = True
            emitted_any = False
            last_chunk: Any = None

            for attempt in range(3):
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
                        last_chunk = chunk
                        text = _extract_chunk_text(chunk)
                        if text:
                            emitted_any = True
                            loop.call_soon_threadsafe(queue.put_nowait, ("chunk", text))

                    if not emitted_any:
                        _raise_for_empty_response(last_chunk, context="chat_stream")
                    loop.call_soon_threadsafe(queue.put_nowait, ("done", None))
                    return
                except APIError as exc:
                    code = getattr(exc, "code", None)
                    if code == 400 and use_thinking and "THINKING" in str(exc).upper() and not emitted_any:
                        use_thinking = False
                        continue
                    if code in (500, 502, 503, 504) and attempt < 2 and not emitted_any:
                        time.sleep(1.0 * (2**attempt))
                        continue
                    loop.call_soon_threadsafe(queue.put_nowait, ("error", _map_gemini_error(exc)))
                    return
                except AppError as exc:
                    loop.call_soon_threadsafe(queue.put_nowait, ("error", exc))
                    return
                except Exception as exc:
                    if attempt < 2 and not emitted_any:
                        time.sleep(1.0 * (2**attempt))
                        continue
                    loop.call_soon_threadsafe(queue.put_nowait, ("error", _map_gemini_error(exc)))
                    return

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()

        while True:
            try:
                kind, payload = await asyncio.wait_for(
                    queue.get(), timeout=settings.gemini_timeout_seconds + 5.0
                )
            except asyncio.TimeoutError as exc:
                raise _map_gemini_error(exc) from exc

            if kind == "chunk":
                yield payload
            elif kind == "done":
                return
            elif kind == "error":
                raise payload
