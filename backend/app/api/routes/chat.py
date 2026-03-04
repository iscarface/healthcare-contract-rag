import json
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from app.api.deps import get_current_user
from app.db import get_db
from app.models.user import User
from app.schemas.chat import ChatRequest, ConversationResponse, ConversationHistoryResponse, MessageResponse
from app.services import chat_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("")
async def chat(
    request: ChatRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    if not request.message.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Message cannot be empty")

    async def event_generator():
        try:
            async for event in chat_service.stream_chat(
                message=request.message,
                user_id=current_user.id,
                session=session,
                conversation_id=request.conversation_id,
            ):
                yield {"data": json.dumps(event)}
        except Exception as e:
            logger.exception("Chat streaming error: %s", e)
            yield {"data": json.dumps({"type": "error", "message": "An error occurred"})}

    return EventSourceResponse(event_generator())


@router.get("/conversations", response_model=list[ConversationResponse])
async def list_conversations(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    return await chat_service.list_conversations(current_user.id, session)


@router.get("/{conversation_id}/history", response_model=ConversationHistoryResponse)
async def get_history(
    conversation_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    result = await chat_service.get_conversation_messages(
        conversation_id, current_user.id, session
    )
    if not result:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

    conv, messages = result
    return ConversationHistoryResponse(
        conversation_id=conv.id,
        messages=[MessageResponse.model_validate(m) for m in messages],
    )
