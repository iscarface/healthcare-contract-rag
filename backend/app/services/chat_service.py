import logging
import uuid
from typing import AsyncIterator, Optional
from datetime import datetime, timezone

from langchain_core.documents import Document as LCDocument
from langchain_core.messages import HumanMessage, AIMessage, BaseMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.runnables import RunnablePassthrough
from langchain_openai import ChatOpenAI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.conversation import Conversation, Message, MessageRole
from app.services.vector_store_service import vector_store_service

logger = logging.getLogger(__name__)
settings = get_settings()

SYSTEM_PROMPT = """You are an expert analyst specializing in value-based healthcare contracts (VBCs).
You help pharmaceutical companies and payers understand contractual terms, financial structures,
and compliance requirements.

Use the provided contract context to answer questions accurately. Always cite which document
your answer comes from. If the context doesn't contain enough information, say so clearly.

Context from contracts:
{context}"""

HISTORY_WINDOW = 10


def _format_docs(docs: list[LCDocument]) -> str:
    parts = []
    for doc in docs:
        filename = doc.metadata.get("filename", "unknown")
        parts.append(f"[Source: {filename}]\n{doc.page_content}")
    return "\n\n---\n\n".join(parts)


def _extract_sources(docs: list[LCDocument]) -> list[dict]:
    seen = set()
    sources = []
    for doc in docs:
        doc_id = doc.metadata.get("document_id", "")
        filename = doc.metadata.get("filename", "unknown")
        excerpt = doc.page_content[:200].strip()
        key = f"{doc_id}:{excerpt[:50]}"
        if key not in seen:
            seen.add(key)
            sources.append({
                "document_id": doc_id,
                "filename": filename,
                "excerpt": excerpt,
            })
    return sources[:5]


async def _rerank(query: str, docs: list[LCDocument], top_k: int = 5) -> list[LCDocument]:
    if not settings.enable_reranking or not docs:
        return docs[:top_k]
    try:
        from flashrank import Ranker, RerankRequest
        ranker = Ranker()
        passages = [{"id": i, "text": doc.page_content} for i, doc in enumerate(docs)]
        request = RerankRequest(query=query, passages=passages)
        results = ranker.rerank(request)
        ranked = sorted(results, key=lambda x: x["score"], reverse=True)
        return [docs[r["id"]] for r in ranked[:top_k]]
    except Exception as e:
        logger.warning("Reranking failed, falling back to embedding order: %s", e)
        return docs[:top_k]


async def get_or_create_conversation(
    user_id: uuid.UUID,
    conversation_id: Optional[str],
    first_message: str,
    session: AsyncSession,
) -> Conversation:
    if conversation_id:
        try:
            cid = uuid.UUID(conversation_id)
        except ValueError:
            cid = None

        if cid:
            result = await session.execute(
                select(Conversation).where(
                    Conversation.id == cid,
                    Conversation.user_id == user_id,
                )
            )
            conv = result.scalar_one_or_none()
            if conv:
                return conv

    title = first_message[:80] + ("..." if len(first_message) > 80 else "")
    conv = Conversation(user_id=user_id, title=title)
    session.add(conv)
    await session.commit()
    await session.refresh(conv)
    return conv


async def get_conversation_history(
    conversation_id: uuid.UUID, session: AsyncSession, limit: int = HISTORY_WINDOW
) -> list[BaseMessage]:
    result = await session.execute(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.desc())
        .limit(limit)
    )
    messages = list(reversed(result.scalars().all()))
    history: list[BaseMessage] = []
    for msg in messages:
        if msg.role == MessageRole.user:
            history.append(HumanMessage(content=msg.content))
        else:
            history.append(AIMessage(content=msg.content))
    return history


async def save_message(
    conversation_id: uuid.UUID,
    role: MessageRole,
    content: str,
    session: AsyncSession,
    sources: Optional[list] = None,
) -> Message:
    msg = Message(
        conversation_id=conversation_id,
        role=role,
        content=content,
        sources=sources,
    )
    session.add(msg)

    result = await session.execute(
        select(Conversation).where(Conversation.id == conversation_id)
    )
    conv = result.scalar_one_or_none()
    if conv:
        conv.updated_at = datetime.now(timezone.utc)

    await session.commit()
    return msg


async def stream_chat(
    message: str,
    user_id: uuid.UUID,
    session: AsyncSession,
    conversation_id: Optional[str] = None,
) -> AsyncIterator[dict]:
    conv = await get_or_create_conversation(user_id, conversation_id, message, session)
    history = await get_conversation_history(conv.id, session)

    retrieved_docs = await vector_store_service.search(message, str(user_id), k=10)
    docs = await _rerank(message, retrieved_docs)
    context = _format_docs(docs)
    sources = _extract_sources(docs)

    yield {"type": "conversation_id", "conversation_id": str(conv.id)}

    await save_message(conv.id, MessageRole.user, message, session)

    prompt = ChatPromptTemplate.from_messages([
        ("system", SYSTEM_PROMPT),
        MessagesPlaceholder("chat_history"),
        ("human", "{question}"),
    ])

    llm = ChatOpenAI(
        model="gpt-4o-mini",
        api_key=settings.openai_api_key,
        temperature=0.1,
        streaming=True,
    )

    chain = (
        RunnablePassthrough.assign(context=lambda _: context)
        | prompt
        | llm
        | StrOutputParser()
    )

    full_response = ""
    async for chunk in chain.astream({"question": message, "chat_history": history}):
        full_response += chunk
        yield {"type": "token", "content": chunk}

    await save_message(conv.id, MessageRole.assistant, full_response, session, sources=sources)
    yield {"type": "done", "sources": sources}


async def list_conversations(user_id: uuid.UUID, session: AsyncSession) -> list[Conversation]:
    result = await session.execute(
        select(Conversation)
        .where(Conversation.user_id == user_id)
        .order_by(Conversation.updated_at.desc())
    )
    return list(result.scalars().all())


async def get_conversation_messages(
    conversation_id: uuid.UUID, user_id: uuid.UUID, session: AsyncSession
) -> Optional[tuple[Conversation, list[Message]]]:
    result = await session.execute(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id,
        )
    )
    conv = result.scalar_one_or_none()
    if not conv:
        return None

    msg_result = await session.execute(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.asc())
    )
    messages = list(msg_result.scalars().all())
    return conv, messages
