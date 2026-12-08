from fastapi import APIRouter, Depends, Response, status

from app.dependencies.auth import AuthenticatedUser, get_current_user
from app.schemas.models import ChatSessionResponse, CreateChatRequest, UpdateChatRequest
from app.services.database_service import DatabaseService

router = APIRouter(prefix="/api/chats", tags=["Conversations"])


def get_db() -> DatabaseService:
    return DatabaseService()


@router.get("", response_model=list[ChatSessionResponse])
def list_chats(
    user: AuthenticatedUser = Depends(get_current_user),
    db: DatabaseService = Depends(get_db),
) -> list[ChatSessionResponse]:
    sessions = db.list_chat_sessions(user.id)
    return [ChatSessionResponse(**s) for s in sessions]


@router.post("", response_model=ChatSessionResponse, status_code=status.HTTP_201_CREATED)
def create_chat(
    body: CreateChatRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db: DatabaseService = Depends(get_db),
) -> ChatSessionResponse:
    title = (body.title or "New chat").strip() or "New chat"
    session = db.create_chat_session(user.id, title=title)
    return ChatSessionResponse(**session)


@router.get("/{chat_id}", response_model=ChatSessionResponse)
def get_chat(
    chat_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db: DatabaseService = Depends(get_db),
) -> ChatSessionResponse:
    session = db.get_chat_session(user.id, chat_id)
    return ChatSessionResponse(**session)


@router.patch("/{chat_id}", response_model=ChatSessionResponse)
def update_chat(
    chat_id: str,
    body: UpdateChatRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db: DatabaseService = Depends(get_db),
) -> ChatSessionResponse:
    session = db.update_chat_session(user.id, chat_id, title=body.title.strip())
    return ChatSessionResponse(**session)


@router.delete("/{chat_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_chat(
    chat_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db: DatabaseService = Depends(get_db),
) -> Response:
    db.delete_chat_session(user.id, chat_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
