from datetime import datetime, timezone
import threading
from typing import Any, Optional

from supabase import Client, create_client

from app.core.config import get_settings
from app.core.exceptions import AppError

_thread_local = threading.local()


def get_supabase_client() -> Client:
    """Return a thread-local Supabase client so concurrent requests never share one httpx.Client."""
    client: Optional[Client] = getattr(_thread_local, "supabase_client", None)
    if client is not None:
        return client
    settings = get_settings()
    if not settings.is_supabase_configured:
        raise AppError(
            status_code=500,
            error_code="SUPABASE_NOT_CONFIGURED",
            message="Supabase backend credentials are not configured.",
        )
    client = create_client(settings.supabase_url, settings.supabase_secret_key)
    _thread_local.supabase_client = client
    return client


class DatabaseService:
    """Data access layer for Supabase PostgreSQL with explicit per-user ownership checks."""

    def __init__(self, client: Optional[Client] = None) -> None:
        self._client = client

    @property
    def client(self) -> Client:
        return self._client or get_supabase_client()

    # ------------------------------------------------------------------
    # Profiles
    # ------------------------------------------------------------------
    def get_or_create_profile(
        self,
        user_id: str,
        full_name: str,
        avatar_url: Optional[str] = None,
    ) -> dict[str, Any]:
        try:
            resp = (
                self.client.table("profiles")
                .select("*")
                .eq("id", user_id)
                .limit(1)
                .execute()
            )
            if resp.data:
                return resp.data[0]

            insert_resp = (
                self.client.table("profiles")
                .insert(
                    {
                        "id": user_id,
                        "full_name": full_name or "User",
                        "avatar_url": avatar_url,
                    }
                )
                .execute()
            )
            if insert_resp.data:
                return insert_resp.data[0]
            raise AppError(
                status_code=500,
                error_code="DATABASE_ERROR",
                message="Could not initialize user profile.",
                retryable=True,
            )
        except AppError:
            raise
        except Exception as exc:
            raise AppError(
                status_code=500,
                error_code="DATABASE_ERROR",
                message="Failed to load user profile from database.",
                retryable=True,
            ) from exc

    def update_profile(self, user_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        if not updates:
            return self.get_or_create_profile(user_id, "User")
        try:
            resp = (
                self.client.table("profiles")
                .update(updates)
                .eq("id", user_id)
                .execute()
            )
            if resp.data:
                return resp.data[0]
            raise AppError(
                status_code=404,
                error_code="NOT_FOUND",
                message="User profile not found.",
            )
        except AppError:
            raise
        except Exception as exc:
            raise AppError(
                status_code=500,
                error_code="DATABASE_ERROR",
                message="Failed to update user profile.",
                retryable=True,
            ) from exc

    # ------------------------------------------------------------------
    # API Settings
    # ------------------------------------------------------------------
    def get_api_settings(self, user_id: str) -> Optional[dict[str, Any]]:
        try:
            resp = (
                self.client.table("api_settings")
                .select("*")
                .eq("user_id", user_id)
                .limit(1)
                .execute()
            )
            return resp.data[0] if resp.data else None
        except Exception as exc:
            raise AppError(
                status_code=500,
                error_code="DATABASE_ERROR",
                message="Failed to retrieve API settings.",
                retryable=True,
            ) from exc

    def upsert_api_settings(
        self,
        user_id: str,
        encrypted_api_key: Optional[str],
        key_last_four: Optional[str],
        selected_model: str,
    ) -> dict[str, Any]:
        try:
            existing = self.get_api_settings(user_id)
            payload: dict[str, Any] = {
                "user_id": user_id,
                "provider": "google_gemini",
                "selected_model": selected_model,
            }
            if encrypted_api_key is not None:
                payload["encrypted_api_key"] = encrypted_api_key
                payload["key_last_four"] = key_last_four

            if existing:
                resp = (
                    self.client.table("api_settings")
                    .update(payload)
                    .eq("user_id", user_id)
                    .execute()
                )
            else:
                resp = self.client.table("api_settings").insert(payload).execute()

            if resp.data:
                return resp.data[0]
            raise AppError(
                status_code=500,
                error_code="DATABASE_ERROR",
                message="Failed to save API settings.",
                retryable=True,
            )
        except AppError:
            raise
        except Exception as exc:
            raise AppError(
                status_code=500,
                error_code="DATABASE_ERROR",
                message="Failed to save API settings.",
                retryable=True,
            ) from exc

    def remove_api_key(self, user_id: str) -> None:
        try:
            existing = self.get_api_settings(user_id)
            if not existing:
                return
            (
                self.client.table("api_settings")
                .update({"encrypted_api_key": None, "key_last_four": None})
                .eq("user_id", user_id)
                .execute()
            )
        except Exception as exc:
            raise AppError(
                status_code=500,
                error_code="DATABASE_ERROR",
                message="Failed to remove API key.",
                retryable=True,
            ) from exc

    # ------------------------------------------------------------------
    # Chat Sessions
    # ------------------------------------------------------------------
    def list_chat_sessions(self, user_id: str) -> list[dict[str, Any]]:
        try:
            resp = (
                self.client.table("chat_sessions")
                .select("*")
                .eq("user_id", user_id)
                .order("updated_at", desc=True)
                .execute()
            )
            return resp.data or []
        except Exception as exc:
            raise AppError(
                status_code=500,
                error_code="DATABASE_ERROR",
                message="Failed to load conversations.",
                retryable=True,
            ) from exc

    def create_chat_session(self, user_id: str, title: str = "New chat") -> dict[str, Any]:
        try:
            resp = (
                self.client.table("chat_sessions")
                .insert({"user_id": user_id, "title": title})
                .execute()
            )
            if resp.data:
                return resp.data[0]
            raise AppError(
                status_code=500,
                error_code="DATABASE_ERROR",
                message="Failed to create conversation.",
                retryable=True,
            )
        except AppError:
            raise
        except Exception as exc:
            raise AppError(
                status_code=500,
                error_code="DATABASE_ERROR",
                message="Failed to create conversation.",
                retryable=True,
            ) from exc

    def get_chat_session(self, user_id: str, chat_id: str) -> dict[str, Any]:
        try:
            resp = (
                self.client.table("chat_sessions")
                .select("*")
                .eq("id", chat_id)
                .eq("user_id", user_id)
                .limit(1)
                .execute()
            )
            if not resp.data:
                raise AppError(
                    status_code=404,
                    error_code="NOT_FOUND",
                    message="Conversation not found.",
                )
            return resp.data[0]
        except AppError:
            raise
        except Exception as exc:
            raise AppError(
                status_code=500,
                error_code="DATABASE_ERROR",
                message="Failed to load conversation.",
                retryable=True,
            ) from exc

    def update_chat_session(
        self, user_id: str, chat_id: str, title: str
    ) -> dict[str, Any]:
        self.get_chat_session(user_id, chat_id)
        try:
            resp = (
                self.client.table("chat_sessions")
                .update({"title": title})
                .eq("id", chat_id)
                .eq("user_id", user_id)
                .execute()
            )
            if resp.data:
                return resp.data[0]
            raise AppError(
                status_code=404,
                error_code="NOT_FOUND",
                message="Conversation not found.",
            )
        except AppError:
            raise
        except Exception as exc:
            raise AppError(
                status_code=500,
                error_code="DATABASE_ERROR",
                message="Failed to rename conversation.",
                retryable=True,
            ) from exc

    def touch_chat_session(self, user_id: str, chat_id: str) -> None:
        try:
            (
                self.client.table("chat_sessions")
                .update({"updated_at": datetime.now(timezone.utc).isoformat()})
                .eq("id", chat_id)
                .eq("user_id", user_id)
                .execute()
            )
        except Exception:
            pass

    def delete_chat_session(self, user_id: str, chat_id: str) -> None:
        self.get_chat_session(user_id, chat_id)
        try:
            (
                self.client.table("chat_sessions")
                .delete()
                .eq("id", chat_id)
                .eq("user_id", user_id)
                .execute()
            )
        except Exception as exc:
            raise AppError(
                status_code=500,
                error_code="DATABASE_ERROR",
                message="Failed to delete conversation.",
                retryable=True,
            ) from exc

    # ------------------------------------------------------------------
    # Messages
    # ------------------------------------------------------------------
    def list_messages(
        self, user_id: str, chat_id: str, verify_ownership: bool = True
    ) -> list[dict[str, Any]]:
        if verify_ownership:
            self.get_chat_session(user_id, chat_id)
        try:
            resp = (
                self.client.table("messages")
                .select("*")
                .eq("session_id", chat_id)
                .order("created_at", desc=False)
                .execute()
            )
            return resp.data or []
        except Exception as exc:
            raise AppError(
                status_code=500,
                error_code="DATABASE_ERROR",
                message="Failed to load messages.",
                retryable=True,
            ) from exc

    def get_message(
        self, user_id: str, chat_id: str, message_id: str
    ) -> dict[str, Any]:
        self.get_chat_session(user_id, chat_id)
        try:
            resp = (
                self.client.table("messages")
                .select("*")
                .eq("id", message_id)
                .eq("session_id", chat_id)
                .limit(1)
                .execute()
            )
            if not resp.data:
                raise AppError(
                    status_code=404,
                    error_code="NOT_FOUND",
                    message="Message not found.",
                )
            return resp.data[0]
        except AppError:
            raise
        except Exception as exc:
            raise AppError(
                status_code=500,
                error_code="DATABASE_ERROR",
                message="Failed to load message.",
                retryable=True,
            ) from exc

    def create_message(
        self,
        user_id: str,
        chat_id: str,
        role: str,
        content: str,
        model: Optional[str] = None,
        status: str = "completed",
        verify_ownership: bool = True,
        touch_session: bool = True,
    ) -> dict[str, Any]:
        if verify_ownership:
            self.get_chat_session(user_id, chat_id)
        try:
            resp = (
                self.client.table("messages")
                .insert(
                    {
                        "session_id": chat_id,
                        "role": role,
                        "content": content,
                        "model": model,
                        "status": status,
                    }
                )
                .execute()
            )
            if resp.data:
                if touch_session:
                    self.touch_chat_session(user_id, chat_id)
                return resp.data[0]
            raise AppError(
                status_code=500,
                error_code="DATABASE_ERROR",
                message="Failed to save message.",
                retryable=True,
            )
        except AppError:
            raise
        except Exception as exc:
            raise AppError(
                status_code=500,
                error_code="DATABASE_ERROR",
                message="Failed to save message.",
                retryable=True,
            ) from exc

    def update_message(
        self,
        user_id: str,
        chat_id: str,
        message_id: str,
        content: str,
        model: Optional[str] = None,
        status: str = "completed",
    ) -> dict[str, Any]:
        self.get_message(user_id, chat_id, message_id)
        try:
            resp = (
                self.client.table("messages")
                .update({"content": content, "model": model, "status": status})
                .eq("id", message_id)
                .eq("session_id", chat_id)
                .execute()
            )
            if resp.data:
                self.touch_chat_session(user_id, chat_id)
                return resp.data[0]
            raise AppError(
                status_code=404,
                error_code="NOT_FOUND",
                message="Message not found.",
            )
        except AppError:
            raise
        except Exception as exc:
            raise AppError(
                status_code=500,
                error_code="DATABASE_ERROR",
                message="Failed to update message.",
                retryable=True,
            ) from exc
