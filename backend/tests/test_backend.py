from datetime import datetime, timezone
import os
import sys
import uuid

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from google.genai.errors import APIError
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.exceptions import AppError
from app.dependencies.auth import AuthenticatedUser, get_current_user
from app.routers import chats, messages, profile, settings as settings_router
from app.services.encryption_service import EncryptionService
from types import SimpleNamespace
from app.services.gemini_service import (
    _extract_text_or_raise,
    _map_gemini_error,
    _normalize_model_id,
)
from main import app


class FakeDatabaseService:
    """In-memory mock of DatabaseService for isolated unit/API tests."""

    def __init__(self) -> None:
        self.profiles: dict[str, dict] = {}
        self.api_settings: dict[str, dict] = {}
        self.chats: dict[str, dict] = {}
        self.messages: dict[str, list[dict]] = {}

    def get_or_create_profile(self, user_id: str, full_name: str, avatar_url=None) -> dict:
        if user_id not in self.profiles:
            now = datetime.now(timezone.utc)
            self.profiles[user_id] = {
                "id": user_id,
                "full_name": full_name,
                "avatar_url": avatar_url,
                "theme": "system",
                "preferred_language": "English",
                "chat_history_enabled": True,
                "created_at": now,
                "updated_at": now,
            }
        return self.profiles[user_id]

    def update_profile(self, user_id: str, updates: dict) -> dict:
        prof = self.get_or_create_profile(user_id, "User")
        prof.update(updates)
        prof["updated_at"] = datetime.now(timezone.utc)
        return prof

    def get_api_settings(self, user_id: str):
        return self.api_settings.get(user_id)

    def upsert_api_settings(
        self, user_id: str, encrypted_api_key, key_last_four, selected_model: str
    ) -> dict:
        existing = self.api_settings.get(user_id, {})
        now = datetime.now(timezone.utc)
        record = {
            "id": existing.get("id", str(uuid.uuid4())),
            "user_id": user_id,
            "provider": "google_gemini",
            "encrypted_api_key": (
                encrypted_api_key
                if encrypted_api_key is not None
                else existing.get("encrypted_api_key")
            ),
            "key_last_four": (
                key_last_four
                if key_last_four is not None
                else existing.get("key_last_four")
            ),
            "selected_model": selected_model,
            "created_at": existing.get("created_at", now),
            "updated_at": now,
        }
        self.api_settings[user_id] = record
        return record

    def remove_api_key(self, user_id: str) -> None:
        if user_id in self.api_settings:
            self.api_settings[user_id]["encrypted_api_key"] = None
            self.api_settings[user_id]["key_last_four"] = None

    def list_chat_sessions(self, user_id: str) -> list[dict]:
        return [c for c in self.chats.values() if c["user_id"] == user_id]

    def create_chat_session(self, user_id: str, title: str = "New chat") -> dict:
        now = datetime.now(timezone.utc)
        cid = str(uuid.uuid4())
        chat = {
            "id": cid,
            "user_id": user_id,
            "title": title,
            "created_at": now,
            "updated_at": now,
        }
        self.chats[cid] = chat
        self.messages[cid] = []
        return chat

    def get_chat_session(self, user_id: str, chat_id: str) -> dict:
        chat = self.chats.get(chat_id)
        if not chat or chat["user_id"] != user_id:
            raise AppError(status_code=404, error_code="NOT_FOUND", message="Conversation not found.")
        return chat

    def update_chat_session(self, user_id: str, chat_id: str, title: str) -> dict:
        chat = self.get_chat_session(user_id, chat_id)
        chat["title"] = title
        chat["updated_at"] = datetime.now(timezone.utc)
        return chat

    def delete_chat_session(self, user_id: str, chat_id: str) -> None:
        self.get_chat_session(user_id, chat_id)
        del self.chats[chat_id]
        self.messages.pop(chat_id, None)

    def list_messages(self, user_id: str, chat_id: str, verify_ownership: bool = True) -> list[dict]:
        if verify_ownership:
            self.get_chat_session(user_id, chat_id)
        return list(self.messages.get(chat_id, []))

    def get_message(self, user_id: str, chat_id: str, message_id: str) -> dict:
        self.get_chat_session(user_id, chat_id)
        for m in self.messages.get(chat_id, []):
            if m["id"] == message_id:
                return m
        raise AppError(status_code=404, error_code="NOT_FOUND", message="Message not found.")

    def create_message(
        self,
        user_id: str,
        chat_id: str,
        role: str,
        content: str,
        model=None,
        status="completed",
        verify_ownership: bool = True,
        touch_session: bool = True,
    ) -> dict:
        if verify_ownership:
            self.get_chat_session(user_id, chat_id)
        msg = {
            "id": str(uuid.uuid4()),
            "session_id": chat_id,
            "role": role,
            "content": content,
            "model": model,
            "status": status,
            "created_at": datetime.now(timezone.utc),
        }
        self.messages[chat_id].append(msg)
        return msg

    def update_message(
        self,
        user_id: str,
        chat_id: str,
        message_id: str,
        content: str,
        model=None,
        status="completed",
    ) -> dict:
        msg = self.get_message(user_id, chat_id, message_id)
        msg["content"] = content
        msg["model"] = model
        msg["status"] = status
        return msg


class FakeGeminiService:
    def __init__(self) -> None:
        self.fail_with_quota = False
        self.fail_verify = False
        self.last_used_key: str | None = None
        self.last_used_model: str | None = None
        self.discovered: list[dict] = [
            {"id": "gemini-3.5-flash-lite", "display_name": "Gemini 3.5 Flash-Lite"},
            {"id": "gemini-3.8-flash", "display_name": "Gemini 3.8 Flash"},
            {"id": "gemini-4-hydrogen", "display_name": "Gemini 4 Hydrogen"},
        ]

    def get_cached_model_ids(self, api_key: str) -> list[str]:
        return [m["id"] for m in self.discovered]

    async def list_available_models(self, api_key: str, force_refresh: bool = False) -> list[dict]:
        return list(self.discovered)

    async def verify_model_generation(self, api_key: str, model: str) -> None:
        self.last_used_key = api_key
        self.last_used_model = model
        if self.fail_verify:
            raise AppError(
                status_code=400,
                error_code="UNSUPPORTED_MODEL",
                message="The configured Gemini model is currently unavailable for this API key.",
                action="update_api_key",
            )

    async def generate_response(
        self, api_key: str, model: str, history: list[dict[str, str]], preferred_language: str = "English"
    ) -> str:
        self.last_used_key = api_key
        self.last_used_model = model
        if self.fail_with_quota:
            raise AppError(
                status_code=429,
                error_code="QUOTA_EXCEEDED",
                message=(
                    "Your Gemini API usage limit has been reached. Please wait until your "
                    "quota resets or update your API key with one that has available quota."
                ),
                detail="429 — Resource exhausted",
                retryable=True,
                action="update_api_key",
            )
        return f"Response using key ending {api_key[-4:]} to: {history[-1]['content']}"

    async def generate_response_stream(
        self, api_key: str, model: str, history: list[dict[str, str]], preferred_language: str = "English"
    ):
        self.last_used_key = api_key
        self.last_used_model = model
        if self.fail_with_quota:
            raise AppError(
                status_code=429,
                error_code="QUOTA_EXCEEDED",
                message=(
                    "Your Gemini API quota has been exceeded. Please check your usage limits or try again later."
                ),
                detail="429 — Resource exhausted",
                retryable=True,
                action="update_api_key",
            )
        yield "Hello "
        yield "from stream!"


@pytest.fixture
def test_env():
    settings_router._verified_cache.clear()
    fernet_secret = Fernet.generate_key().decode("utf-8")
    fake_db = FakeDatabaseService()
    fake_gemini = FakeGeminiService()
    enc = EncryptionService(fernet_secret)

    user_a = AuthenticatedUser(
        id="user-a-uuid",
        email="alice@example.com",
        full_name="Alice",
        avatar_url=None,
        auth_provider="email",
    )
    current_user_holder = {"user": user_a}

    app.dependency_overrides[get_current_user] = lambda: current_user_holder["user"]
    app.dependency_overrides[profile.get_db] = lambda: fake_db
    app.dependency_overrides[settings_router.get_db] = lambda: fake_db
    app.dependency_overrides[settings_router.get_encryption] = lambda: enc
    app.dependency_overrides[settings_router.get_gemini] = lambda: fake_gemini
    app.dependency_overrides[chats.get_db] = lambda: fake_db
    app.dependency_overrides[messages.get_db] = lambda: fake_db
    app.dependency_overrides[messages.get_encryption] = lambda: enc
    app.dependency_overrides[messages.get_gemini] = lambda: fake_gemini

    yield TestClient(app), fake_db, fake_gemini, enc, current_user_holder
    app.dependency_overrides.clear()


def test_health_endpoints():
    client = TestClient(app)
    r1 = client.get("/")
    assert r1.status_code == 200
    assert r1.json()["name"] == "Aivaan API"

    r2 = client.get("/health")
    assert r2.status_code == 200
    assert r2.json()["status"] == "healthy"


def test_protected_endpoint_rejects_unauthenticated():
    app.dependency_overrides.clear()
    client = TestClient(app)
    res = client.get("/api/chats")
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "UNAUTHORIZED"


def test_encryption_roundtrip():
    secret = Fernet.generate_key().decode("utf-8")
    enc = EncryptionService(secret)
    raw = "AIzaSyTestKey1234567890ABCD"
    cipher, last_four = enc.encrypt_api_key(raw)
    assert cipher != raw
    assert last_four == "ABCD"
    assert enc.decrypt_api_key(cipher) == raw


def test_api_key_never_exposed_and_live_replacement(test_env):
    client, fake_db, fake_gemini, _enc, _holder = test_env

    # Save first API key
    res = client.put(
        "/api/settings/api-key",
        json={"api_key": "AIzaSyFirstKey12345678901111", "selected_model": "gemini-2.5-flash"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["has_api_key"] is True
    assert data["masked_api_key"] == "••••••••1111"
    assert "AIzaSyFirstKey" not in res.text
    assert "encrypted_api_key" not in data

    # Create chat and send message
    chat_res = client.post("/api/chats", json={"title": "New chat"})
    chat_id = chat_res.json()["id"]

    msg_res = client.post(f"/api/chats/{chat_id}/messages", json={"content": "What is Python?"})
    assert msg_res.status_code == 200
    assert "1111" in msg_res.json()["assistant_message"]["content"]

    # Replace API key without restart
    res2 = client.put(
        "/api/settings/api-key",
        json={"api_key": "AIzaSySecondKey1234567892222", "selected_model": "gemini-2.5-flash"},
    )
    assert res2.status_code == 200
    assert res2.json()["masked_api_key"] == "••••••••2222"

    msg_res2 = client.post(f"/api/chats/{chat_id}/messages", json={"content": "Give an example"})
    assert msg_res2.status_code == 200
    assert "2222" in msg_res2.json()["assistant_message"]["content"]


def test_quota_error_and_retry_without_duplicate_user_message(test_env):
    client, _fake_db, fake_gemini, _enc, _holder = test_env

    client.put(
        "/api/settings/api-key",
        json={"api_key": "AIzaSyQuotaKey12345678909999", "selected_model": "gemini-2.5-flash"},
    )
    chat_id = client.post("/api/chats", json={"title": "New chat"}).json()["id"]

    # Trigger 429 quota exceeded
    fake_gemini.fail_with_quota = True
    err_res = client.post(f"/api/chats/{chat_id}/messages", json={"content": "Explain gravity"})
    assert err_res.status_code == 429
    err_body = err_res.json()["error"]
    assert err_body["code"] == "QUOTA_EXCEEDED"
    assert err_body["detail"] == "429 — Resource exhausted"
    assert err_body["action"] == "update_api_key"

    # Verify 1 user message + 1 failed assistant message exist
    msgs = client.get(f"/api/chats/{chat_id}/messages").json()
    assert len(msgs) == 2
    assert msgs[0]["role"] == "user"
    assert msgs[1]["role"] == "assistant"
    assert msgs[1]["status"] == "error"

    # Update key and retry failed assistant message
    fake_gemini.fail_with_quota = False
    client.put(
        "/api/settings/api-key",
        json={"api_key": "AIzaSyFreshKey12345678908888", "selected_model": "gemini-2.5-flash"},
    )
    retry_res = client.post(f"/api/chats/{chat_id}/messages/{msgs[1]['id']}/retry")
    assert retry_res.status_code == 200
    assert retry_res.json()["status"] == "completed"
    assert "8888" in retry_res.json()["content"]

    # Ensure user message was NOT duplicated
    msgs_after = client.get(f"/api/chats/{chat_id}/messages").json()
    assert len(msgs_after) == 2
    assert msgs_after[0]["content"] == "Explain gravity"
    assert msgs_after[1]["status"] == "completed"


def test_cross_user_ownership_enforced(test_env):
    client, _fake_db, _fake_gemini, _enc, holder = test_env
    chat_id = client.post("/api/chats", json={"title": "Alice Private"}).json()["id"]

    # Switch to User B
    holder["user"] = AuthenticatedUser(
        id="user-b-uuid",
        email="bob@example.com",
        full_name="Bob",
        avatar_url=None,
        auth_provider="email",
    )
    assert client.get(f"/api/chats/{chat_id}").status_code == 404
    assert client.delete(f"/api/chats/{chat_id}").status_code == 404


def test_gemini_429_api_error_mapping():
    exc = APIError(code=429, response_json={"error": {"message": "RESOURCE_EXHAUSTED"}})
    mapped = _map_gemini_error(exc)
    assert mapped.status_code == 429
    assert mapped.error_code == "QUOTA_EXCEEDED"
    assert mapped.action == "update_api_key"


def test_test_connection_does_not_overwrite_saved_key(test_env):
    client, _fake_db, _fake_gemini, _enc, _holder = test_env

    # Save initial key
    client.put(
        "/api/settings/api-key",
        json={"api_key": "AIzaSySavedKey1234567890ABCD", "selected_model": "gemini-2.5-flash"},
    )

    # Test a different candidate key
    test_res = client.post(
        "/api/settings/test",
        json={"api_key": "AIzaSyCandidateKey123456789WXYZ"},
    )
    assert test_res.status_code == 200
    assert test_res.json()["valid"] is True
    assert "AIzaSyCandidateKey" not in test_res.text

    # Saved key must still be the original one
    settings_res = client.get("/api/settings")
    assert settings_res.status_code == 200
    assert settings_res.json()["masked_api_key"] == "••••••••ABCD"

    # Empty input tests the existing saved key using the user's saved selected_model
    saved_test_res = client.post("/api/settings/test", json={})
    assert saved_test_res.status_code == 200
    assert saved_test_res.json()["valid"] is True
    assert saved_test_res.json()["status"] == "verified"
    assert saved_test_res.json()["model"] == "gemini-2.5-flash"

    # Short invalid key returns friendly 400 error
    bad_res = client.post("/api/settings/test", json={"api_key": "short"})
    assert bad_res.status_code == 400
    assert bad_res.json()["error"]["code"] == "INVALID_API_KEY"


def test_configured_model_from_env_and_normalization(monkeypatch, test_env):
    client, _fake_db, fake_gemini, _enc, _holder = test_env
    monkeypatch.setenv("GEMINI_MODEL", "models/gemini-4-hydrogen")

    r1 = client.put(
        "/api/settings/api-key",
        json={"api_key": "AIzaSySavedKey1234567890ABCD"},
    )
    assert r1.status_code == 200
    assert r1.json()["configured_model"] == "gemini-4-hydrogen"
    assert r1.json()["connection_status"] == "verified"
    assert fake_gemini.last_used_model == "gemini-4-hydrogen"
    assert _normalize_model_id("models/models/gemini-4-hydrogen") == "gemini-4-hydrogen"


def test_save_preserves_existing_key_on_verification_failure(test_env):
    client, _fake_db, fake_gemini, _enc, _holder = test_env

    r1 = client.put(
        "/api/settings/api-key",
        json={"api_key": "AIzaSySavedKey1234567890ABCD"},
    )
    assert r1.status_code == 200

    fake_gemini.fail_verify = True
    r2 = client.put(
        "/api/settings/api-key",
        json={"api_key": "AIzaSyBadNewKey1234567890EFGH"},
    )
    assert r2.status_code == 400
    assert r2.json()["error"]["code"] == "UNSUPPORTED_MODEL"
    assert client.get("/api/settings").json()["masked_api_key"] == "••••••••ABCD"


def test_error_mapping_variants():
    not_found = _map_gemini_error(
        APIError(code=404, response_json={"error": {"message": "models/x is not found"}})
    )
    assert not_found.error_code == "UNSUPPORTED_MODEL"

    invalid_key = _map_gemini_error(
        APIError(code=400, response_json={"error": {"message": "API_KEY_INVALID"}})
    )
    assert invalid_key.error_code == "INVALID_API_KEY"
    assert invalid_key.action == "update_api_key"

    billing = _map_gemini_error(
        APIError(code=403, response_json={"error": {"message": "FAILED_PRECONDITION: enable billing"}})
    )
    assert billing.error_code == "BILLING_REQUIRED"


def test_response_extraction_and_diagnostics():
    # Extracts non-thought part when response.text is None
    resp_with_thoughts = SimpleNamespace(
        text=None,
        prompt_feedback=None,
        usage_metadata=SimpleNamespace(prompt_token_count=5, thoughts_token_count=20, candidates_token_count=2),
        candidates=[
            SimpleNamespace(
                finish_reason="STOP",
                content=SimpleNamespace(
                    parts=[
                        SimpleNamespace(thought=True, text="internal reasoning"),
                        SimpleNamespace(thought=False, text="Hello"),
                    ]
                ),
            )
        ],
    )
    assert _extract_text_or_raise(resp_with_thoughts, context="verification") == "Hello"

    # Distinguishes MAX_TOKENS exhaustion from generic empty response
    resp_max_tokens = SimpleNamespace(
        text=None,
        prompt_feedback=None,
        usage_metadata=SimpleNamespace(prompt_token_count=5, thoughts_token_count=8, candidates_token_count=0),
        candidates=[SimpleNamespace(finish_reason="MAX_TOKENS", content=SimpleNamespace(parts=[]))],
    )
    with pytest.raises(AppError) as exc_info:
        _extract_text_or_raise(resp_max_tokens, context="verification")
    assert exc_info.value.error_code == "MAX_TOKENS_EXHAUSTED"

    # Distinguishes safety block
    resp_safety = SimpleNamespace(
        text=None,
        prompt_feedback=SimpleNamespace(block_reason="SAFETY"),
        usage_metadata=None,
        candidates=[],
    )
    with pytest.raises(AppError) as exc_safety:
        _extract_text_or_raise(resp_safety, context="chat")
    assert exc_safety.value.error_code == "CONTENT_BLOCKED"


def test_503_high_demand_mapping_and_bounded_retries(monkeypatch):
    from app.services.gemini_service import GeminiService

    exc_503 = APIError(
        code=503,
        response_json={
            "error": {
                "code": 503,
                "status": "UNAVAILABLE",
                "message": "This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.",
            }
        },
    )
    mapped = _map_gemini_error(exc_503)
    assert mapped.status_code == 503
    assert mapped.error_code == "GEMINI_UNAVAILABLE"
    assert mapped.message == "Gemini is currently experiencing high demand. Please try again shortly."
    assert mapped.retryable is True
    assert mapped.action == "retry"

    # Verify bounded retry (max 3 attempts) without sleeping
    monkeypatch.setattr("app.services.gemini_service.time.sleep", lambda _s: None)
    service = GeminiService()

    attempts = {"count": 0}

    def always_503():
        attempts["count"] += 1
        raise exc_503

    with pytest.raises(APIError):
        service._call_with_transient_retry(always_503)
    assert attempts["count"] == 3

    # Succeeds on 3rd attempt
    attempts_recover = {"count": 0}

    def recover_on_third():
        attempts_recover["count"] += 1
        if attempts_recover["count"] < 3:
            raise exc_503
        return "ok"

    assert service._call_with_transient_retry(recover_on_third) == "ok"
    assert attempts_recover["count"] == 3


def test_streaming_chat_and_thinking_config(test_env):
    from app.services.gemini_service import GeminiService, _build_thinking_config

    flash_cfg = _build_thinking_config("gemini-2.5-flash")
    assert flash_cfg is not None
    assert flash_cfg.thinking_budget == 0

    h4_cfg = _build_thinking_config("gemini-4-hydrogen")
    assert h4_cfg is not None
    assert str(h4_cfg.thinking_level).upper().endswith("LOW")

    sdk_client = GeminiService()._build_client("AIzaSyTestKey1234567890")
    assert sdk_client._api_client._http_options.timeout == 45000

    client, _fake_db, _fake_gemini, _enc, _holder = test_env
    client.put("/api/settings/api-key", json={"api_key": "AIzaSyStreamKey1234567890ABCD"})
    chat_id = client.post("/api/chats", json={"title": "New chat"}).json()["id"]

    res = client.post(f"/api/chats/{chat_id}/messages/stream", json={"content": "Hi"})
    assert res.status_code == 200
    assert "event: meta" in res.text
    assert "event: chunk" in res.text
    assert "Hello " in res.text
    assert "from stream!" in res.text
    assert "event: done" in res.text

    msgs = client.get(f"/api/chats/{chat_id}/messages").json()
    assert len(msgs) == 2
    assert msgs[0]["content"] == "Hi"
    assert msgs[1]["content"] == "Hello from stream!"


def test_httpx_timeout_network_and_rate_limit_classification():
    import httpx

    # Without discovered_models, must not force legacy 2.5 fallbacks
    no_disc = _map_gemini_error(httpx.ReadTimeout("read timed out"), model="gemini-3.8-flash")
    assert no_disc.status_code == 504
    assert no_disc.error_code == "GEMINI_TIMEOUT"
    assert no_disc.fallback_model is None

    discovered = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-4-hydrogen"]
    timeout_err = _map_gemini_error(
        httpx.ReadTimeout("read timed out"),
        model="gemini-4-hydrogen",
        discovered_models=discovered,
    )
    assert timeout_err.status_code == 504
    assert timeout_err.error_code == "GEMINI_TIMEOUT"
    assert timeout_err.fallback_model == "gemini-3.5-flash-lite"

    conn_err = _map_gemini_error(httpx.ConnectError("dns failed"), model="gemini-3.8-flash")
    assert conn_err.status_code == 503
    assert conn_err.error_code == "GEMINI_CONNECTION_ERROR"

    rate_err = _map_gemini_error(
        APIError(code=429, response_json={"error": {"message": "RATE_LIMIT_EXCEEDED: too many requests per minute"}}),
        model="gemini-4-hydrogen",
        discovered_models=discovered,
    )
    assert rate_err.status_code == 429
    assert rate_err.error_code == "RATE_LIMITED"
    assert rate_err.action == "retry"
    assert rate_err.fallback_model == "gemini-3.5-flash-lite"


def test_non_transient_errors_are_not_retried(monkeypatch):
    from app.services.gemini_service import GeminiService

    monkeypatch.setattr("app.services.gemini_service.time.sleep", lambda _s: None)
    service = GeminiService()
    attempts = {"count": 0}

    def fail_401():
        attempts["count"] += 1
        raise APIError(code=401, response_json={"error": {"message": "API_KEY_INVALID"}})

    with pytest.raises(APIError):
        service._call_with_transient_retry(fail_401, model="gemini-2.5-flash", context="test")
    assert attempts["count"] == 1


def test_optional_flash_fallback_requires_consent(test_env):
    client, _fake_db, _fake_gemini, _enc, _holder = test_env

    class UnavailableProGeminiService(FakeGeminiService):
        def __init__(self) -> None:
            super().__init__()
            self.calls: list[str] = []

        async def generate_response(self, api_key: str, model: str, history: list[dict[str, str]], preferred_language: str = "English") -> str:
            self.calls.append(model)
            if model == "gemini-2.5-pro":
                raise AppError(
                    status_code=503,
                    error_code="GEMINI_UNAVAILABLE",
                    message="Gemini is currently experiencing high demand.",
                    detail="503 — Service unavailable",
                    retryable=True,
                    action="retry",
                    fallback_model="gemini-2.5-flash-lite",
                )
            return f"Fallback reply from {model} using key {api_key[-4:]}"

    pro_gemini = UnavailableProGeminiService()
    app.dependency_overrides[settings_router.get_gemini] = lambda: pro_gemini
    app.dependency_overrides[messages.get_gemini] = lambda: pro_gemini

    client.put(
        "/api/settings/api-key",
        json={"api_key": "AIzaSyProKey12345678905555", "selected_model": "gemini-2.5-pro"},
    )
    chat_id = client.post("/api/chats", json={"title": "Fallback test"}).json()["id"]

    # Without consent: fails with 503 and suggests fallback_model, no silent switch
    r_no_consent = client.post(f"/api/chats/{chat_id}/messages", json={"content": "Hello"})
    assert r_no_consent.status_code == 503
    assert r_no_consent.json()["error"]["fallback_model"] == "gemini-2.5-flash-lite"
    assert pro_gemini.calls == ["gemini-2.5-pro"]

    # With explicit user consent on retry: uses fallback model and updates message in-place
    msgs = client.get(f"/api/chats/{chat_id}/messages").json()
    err_msg_id = msgs[1]["id"]
    r_consent = client.post(
        f"/api/chats/{chat_id}/messages/{err_msg_id}/retry",
        json={"allow_fallback": True, "fallback_model": "gemini-2.5-flash-lite"},
    )
    assert r_consent.status_code == 200
    assert r_consent.json()["model"] == "gemini-2.5-flash-lite"
    assert "Fallback reply from gemini-2.5-flash-lite" in r_consent.json()["content"]
    # Still only 1 user message + 1 assistant message (no duplicate)
    msgs_after = client.get(f"/api/chats/{chat_id}/messages").json()
    assert len(msgs_after) == 2


def test_reuse_user_message_id_and_model_patch(test_env):
    client, _fake_db, fake_gemini, _enc, _holder = test_env

    client.put(
        "/api/settings/api-key",
        json={"api_key": "AIzaSyKeyA12345678901234", "selected_model": "gemini-2.5-flash"},
    )
    patch_res = client.patch("/api/settings/model", json={"selected_model": "gemini-2.5-pro"})
    assert patch_res.status_code == 200
    assert patch_res.json()["selected_model"] == "gemini-2.5-pro"

    chat_id = client.post("/api/chats", json={"title": "Dedup test"}).json()["id"]
    first = client.post(f"/api/chats/{chat_id}/messages", json={"content": "Question 1"})
    assert first.status_code == 200
    assert fake_gemini.last_used_model == "gemini-2.5-pro"
    user_msg_id = first.json()["user_message"]["id"]

    # Re-sending with reuse_user_message_id must not create a second user message
    second = client.post(
        f"/api/chats/{chat_id}/messages",
        json={"content": "Question 1", "reuse_user_message_id": user_msg_id},
    )
    assert second.status_code == 200
    all_msgs = client.get(f"/api/chats/{chat_id}/messages").json()
    user_msgs = [m for m in all_msgs if m["role"] == "user"]
    assert len(user_msgs) == 1


def test_two_users_concurrent_keys_and_models():
    import asyncio
    from fastapi import Header

    settings_router._verified_cache.clear()
    fernet_secret = Fernet.generate_key().decode("utf-8")
    fake_db = FakeDatabaseService()
    enc = EncryptionService(fernet_secret)

    class RecordingGeminiService(FakeGeminiService):
        async def generate_response(self, api_key: str, model: str, history: list[dict[str, str]], preferred_language: str = "English") -> str:
            await asyncio.sleep(0.02)
            return f"model={model}|key_tail={api_key[-4:]}|prompt={history[-1]['content']}"

    rec_gemini = RecordingGeminiService()

    def auth_by_header(authorization: str | None = Header(default=None)) -> AuthenticatedUser:
        if authorization == "Bearer token-alice":
            return AuthenticatedUser(id="user-alice", email="a@example.com", full_name="Alice", avatar_url=None, auth_provider="email")
        if authorization == "Bearer token-bob":
            return AuthenticatedUser(id="user-bob", email="b@example.com", full_name="Bob", avatar_url=None, auth_provider="email")
        raise AppError(status_code=401, error_code="UNAUTHORIZED", message="Unauthorized")

    app.dependency_overrides[get_current_user] = auth_by_header
    app.dependency_overrides[settings_router.get_db] = lambda: fake_db
    app.dependency_overrides[settings_router.get_encryption] = lambda: enc
    app.dependency_overrides[settings_router.get_gemini] = lambda: rec_gemini
    app.dependency_overrides[chats.get_db] = lambda: fake_db
    app.dependency_overrides[messages.get_db] = lambda: fake_db
    app.dependency_overrides[messages.get_encryption] = lambda: enc
    app.dependency_overrides[messages.get_gemini] = lambda: rec_gemini

    try:
        client = TestClient(app)
        h_alice = {"Authorization": "Bearer token-alice"}
        h_bob = {"Authorization": "Bearer token-bob"}

        assert client.put(
            "/api/settings/api-key",
            headers=h_alice,
            json={"api_key": "AIzaSyAliceKey123456789AAAA", "selected_model": "gemini-2.5-pro"},
        ).status_code == 200
        assert client.put(
            "/api/settings/api-key",
            headers=h_bob,
            json={"api_key": "AIzaSyBobKey12345678900BBBB", "selected_model": "gemini-2.5-flash-lite"},
        ).status_code == 200

        chat_alice = client.post("/api/chats", headers=h_alice, json={"title": "Alice"}).json()["id"]
        chat_bob = client.post("/api/chats", headers=h_bob, json={"title": "Bob"}).json()["id"]

        import httpx as real_httpx

        async def run_concurrent():
            transport = real_httpx.ASGITransport(app=app)
            async with real_httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
                r_a, r_b = await asyncio.gather(
                    ac.post(f"/api/chats/{chat_alice}/messages", headers=h_alice, json={"content": "From Alice"}),
                    ac.post(f"/api/chats/{chat_bob}/messages", headers=h_bob, json={"content": "From Bob"}),
                )
                return r_a, r_b

        res_a, res_b = asyncio.run(run_concurrent())
        assert res_a.status_code == 200
        assert res_b.status_code == 200
        assert res_a.json()["assistant_message"]["model"] == "gemini-2.5-pro"
        assert "model=gemini-2.5-pro|key_tail=AAAA|prompt=From Alice" == res_a.json()["assistant_message"]["content"]
        assert res_b.json()["assistant_message"]["model"] == "gemini-2.5-flash-lite"
        assert "model=gemini-2.5-flash-lite|key_tail=BBBB|prompt=From Bob" == res_b.json()["assistant_message"]["content"]
    finally:
        app.dependency_overrides.clear()


def test_dynamic_model_discovery_and_caching(monkeypatch):
    from app.services.gemini_service import GeminiService, _model_cache, pick_default_model

    _model_cache.clear()
    list_calls = {"count": 0}

    fake_models = [
        SimpleNamespace(name="models/gemini-3.5-flash-lite", display_name="Gemini 3.5 Flash-Lite", supported_actions=["generateContent"]),
        SimpleNamespace(name="models/gemini-3.8-flash", display_name="Gemini 3.8 Flash", supported_actions=["generateContent"]),
        SimpleNamespace(name="models/gemini-4-hydrogen", display_name="Gemini 4 Hydrogen", supported_actions=["generateContent"]),
        SimpleNamespace(name="models/text-embedding-004", display_name="Embedding", supported_actions=["embedContent"]),
        SimpleNamespace(name="models/imagen-3.0-generate-002", display_name="Imagen 3", supported_actions=["generateContent"]),
    ]

    class FakeSDKClient:
        def __init__(self):
            self.models = SimpleNamespace(list=self._list)

        def _list(self):
            list_calls["count"] += 1
            return fake_models

    service = GeminiService()
    monkeypatch.setattr(service, "_build_client", lambda _key: FakeSDKClient())

    first = service._list_available_models_sync("AIzaSyDiscoverKey1234567890", force_refresh=False)
    ids = [m["id"] for m in first]
    assert ids == ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-4-hydrogen"]
    assert list_calls["count"] == 1
    assert pick_default_model(first) == "gemini-3.5-flash-lite"

    # Second call uses cache
    second = service._list_available_models_sync("AIzaSyDiscoverKey1234567890", force_refresh=False)
    assert [m["id"] for m in second] == ids
    assert list_calls["count"] == 1

    # force_refresh=True hits API again
    service._list_available_models_sync("AIzaSyDiscoverKey1234567890", force_refresh=True)
    assert list_calls["count"] == 2


def test_verify_model_single_request_no_retry_on_404(monkeypatch):
    from app.services.gemini_service import GeminiService

    calls = {"count": 0}

    class FakeSDKClient:
        def __init__(self):
            self.models = SimpleNamespace(generate_content=self._gen)

        def _gen(self, **_kwargs):
            calls["count"] += 1
            raise APIError(code=404, response_json={"error": {"message": "models/gemini-2.5-flash is not found"}})

    service = GeminiService()
    monkeypatch.setattr(service, "_build_client", lambda _key: FakeSDKClient())

    with pytest.raises(APIError):
        service._verify_model_sync("AIzaSyVerifyKey1234567890", "gemini-2.5-flash")
    assert calls["count"] == 1


def test_discover_models_endpoint(test_env):
    client, _fake_db, _fake_gemini, _enc, _holder = test_env

    res = client.post(
        "/api/settings/models/discover",
        json={"api_key": "AIzaSyDiscoverKey1234567890", "force_refresh": True},
    )
    assert res.status_code == 200
    data = res.json()
    assert [m["id"] for m in data["models"]] == [
        "gemini-3.5-flash-lite",
        "gemini-3.8-flash",
        "gemini-4-hydrogen",
    ]
    assert data["default_model"] == "gemini-3.5-flash-lite"
