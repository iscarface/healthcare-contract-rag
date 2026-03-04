from datetime import datetime
from typing import Optional, Any
from uuid import UUID
from pydantic import BaseModel
from app.models.conversation import MessageRole


class ChatRequest(BaseModel):
    message: str
    conversation_id: Optional[str] = None


class SourceReference(BaseModel):
    document_id: str
    filename: str
    excerpt: str


class MessageResponse(BaseModel):
    id: UUID
    role: MessageRole
    content: str
    sources: Optional[Any] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ConversationResponse(BaseModel):
    id: UUID
    title: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ConversationHistoryResponse(BaseModel):
    conversation_id: UUID
    messages: list[MessageResponse]
