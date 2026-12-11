from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, Field


class ProfileResponse(BaseModel):
    id: str
    full_name: str
    email: Optional[str] = None
    avatar_url: Optional[str] = None
    auth_provider: Optional[str] = None
    theme: Literal["light", "dark", "system"] = "system"
    preferred_language: str = "English"
    chat_history_enabled: bool = True
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    theme: Optional[Literal["light", "dark", "system"]] = None
    preferred_language: Optional[str] = Field(default=None, min_length=2, max_length=60)
    chat_history_enabled: Optional[bool] = None


class ModelInfo(BaseModel):
    id: str
    display_name: str
    description: Optional[str] = None
    input_token_limit: Optional[int] = None
    output_token_limit: Optional[int] = None


class ApiSettingsResponse(BaseModel):
    provider: Literal["google_gemini"] = "google_gemini"
    has_api_key: bool
    masked_api_key: Optional[str] = None
    configured_model: str
    selected_model: Optional[str] = None
    available_models: list[str] = Field(default_factory=list)
    models: list[ModelInfo] = Field(default_factory=list)
    discovery_error: Optional[str] = None
    connection_status: Literal["not_configured", "saved_unverified", "verified"] = "not_configured"
    updated_at: Optional[datetime] = None


class DiscoverModelsRequest(BaseModel):
    api_key: Optional[str] = Field(default=None, max_length=256)
    force_refresh: bool = False


class DiscoverModelsResponse(BaseModel):
    models: list[ModelInfo] = Field(default_factory=list)
    default_model: Optional[str] = None


class TestApiKeyRequest(BaseModel):
    api_key: Optional[str] = Field(default=None, max_length=256)
    model: Optional[str] = Field(default=None, max_length=120)


class TestApiKeyResponse(BaseModel):
    valid: bool
    status: Literal["verified"] = "verified"
    message: str
    model: str


class SaveApiKeyRequest(BaseModel):
    api_key: str = Field(..., min_length=10, max_length=256)
    selected_model: Optional[str] = Field(default=None, max_length=120)


class UpdateModelRequest(BaseModel):
    selected_model: str = Field(..., min_length=3, max_length=120)


class ChatSessionResponse(BaseModel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime


class CreateChatRequest(BaseModel):
    title: Optional[str] = Field(default="New chat", min_length=1, max_length=120)


class UpdateChatRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)


class MessageResponse(BaseModel):
    id: str
    session_id: str
    role: Literal["user", "assistant"]
    content: str
    model: Optional[str] = None
    status: Literal["completed", "error", "pending"] = "completed"
    created_at: datetime


class ContextMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=16000)


class SendMessageRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=16000)
    model: Optional[str] = Field(default=None, max_length=120)
    allow_fallback: bool = False
    fallback_model: Optional[str] = Field(default=None, max_length=120)
    reuse_user_message_id: Optional[str] = Field(default=None, max_length=120)
    context_messages: Optional[list[ContextMessage]] = None


class RetryMessageRequest(BaseModel):
    model: Optional[str] = Field(default=None, max_length=120)
    allow_fallback: bool = False
    fallback_model: Optional[str] = Field(default=None, max_length=120)


class SendMessageResponse(BaseModel):
    user_message: MessageResponse
    assistant_message: MessageResponse
    chat_title: Optional[str] = None
