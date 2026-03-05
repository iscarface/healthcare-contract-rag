import asyncio
import logging
import uuid
from typing import AsyncIterator, Optional
from datetime import datetime, timezone

from langchain_core.documents import Document as LCDocument
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage, BaseMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder, PromptTemplate
from langchain_core.runnables import RunnablePassthrough
from langchain_openai import ChatOpenAI
from langsmith import traceable
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.conversation import Conversation, Message, MessageRole
from app.services.evaluation_service import evaluate_response
from app.services.guardrails_service import run_input_guardrails, run_output_guardrails
from app.services.prompt_service import get_prompt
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

RECENT_WINDOW = 6     # messages kept verbatim in history
SUMMARY_TRIGGER = 8   # total messages before older ones are summarized

SUMMARIZE_PROMPT = PromptTemplate.from_template(
    "Summarize the following conversation excerpt concisely, preserving key facts, "
    "questions asked, and answers given. Focus on information that would help answer future questions.\n\n"
    "{history}\n\nSummary:"
)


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
    return sources


def _diversify(docs: list[LCDocument]) -> list[LCDocument]:
    if not docs:
        return docs
    seen: dict[str, LCDocument] = {}
    remaining: list[LCDocument] = []
    for doc in docs:
        doc_id = doc.metadata.get("document_id", "")
        if doc_id not in seen:
            seen[doc_id] = doc
        else:
            remaining.append(doc)
    result = list(seen.values())
    result.extend(remaining)
    return result


async def _rerank(query: str, docs: list[LCDocument]) -> list[LCDocument]:
    if not settings.enable_reranking or not docs:
        return docs
    try:
        from flashrank import Ranker, RerankRequest
        ranker = Ranker()
        passages = [{"id": i, "text": doc.page_content} for i, doc in enumerate(docs)]
        request = RerankRequest(query=query, passages=passages)
        results = ranker.rerank(request)
        ranked = sorted(results, key=lambda x: x["score"], reverse=True)
        return [docs[r["id"]] for r in ranked]
    except Exception as e:
        logger.warning("Reranking failed, falling back to embedding order: %s", e)
        return docs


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


async def _build_summary(messages: list[BaseMessage]) -> str:
    llm = ChatOpenAI(model=settings.chat_model, api_key=settings.openai_api_key, temperature=0)
    history_text = "\n".join(
        f"{'Human' if isinstance(m, HumanMessage) else 'Assistant'}: {m.content}"
        for m in messages
    )
    chain = SUMMARIZE_PROMPT | llm | StrOutputParser()
    return await chain.ainvoke({"history": history_text})


async def get_conversation_history(
    conv: Conversation, session: AsyncSession
) -> list[BaseMessage]:
    result = await session.execute(
        select(Message)
        .where(Message.conversation_id == conv.id)
        .order_by(Message.created_at.desc())
        .limit(RECENT_WINDOW)
    )
    recent_messages = list(reversed(result.scalars().all()))
    history: list[BaseMessage] = []
    if conv.summary:
        history.append(SystemMessage(content=f"Summary of earlier conversation: {conv.summary}"))
    for msg in recent_messages:
        if msg.role == MessageRole.user:
            history.append(HumanMessage(content=msg.content))
        else:
            history.append(AIMessage(content=msg.content))
    return history


async def _maybe_update_summary(conv: Conversation, session: AsyncSession) -> None:
    count_result = await session.execute(
        select(func.count()).where(Message.conversation_id == conv.id)
    )
    total = count_result.scalar_one()
    if total <= SUMMARY_TRIGGER:
        return

    old_result = await session.execute(
        select(Message)
        .where(Message.conversation_id == conv.id)
        .order_by(Message.created_at.asc())
        .limit(total - RECENT_WINDOW)
    )
    old_messages: list[BaseMessage] = []
    for msg in old_result.scalars().all():
        if msg.role == MessageRole.user:
            old_messages.append(HumanMessage(content=msg.content))
        else:
            old_messages.append(AIMessage(content=msg.content))

    conv.summary = await _build_summary(old_messages)
    await session.commit()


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

    # Input guardrails
    guardrail_msg = await run_input_guardrails(message)
    if guardrail_msg:
        yield {"type": "conversation_id", "conversation_id": str(conv.id)}
        await save_message(conv.id, MessageRole.user, message, session)
        await save_message(conv.id, MessageRole.assistant, guardrail_msg, session)
        yield {"type": "token", "content": guardrail_msg}
        yield {"type": "done", "sources": []}
        return

    history = await get_conversation_history(conv, session)

    # Enrich retrieval query with the most recent human turn so vague follow-ups
    # (e.g. "What about contract 18?") are anchored to the prior topic.
    recent_human = [m.content for m in history if isinstance(m, HumanMessage)]
    search_query = f"{recent_human[-1]} {message}" if recent_human else message

    # Layer 1: Find relevant documents by summary similarity
    relevant_doc_ids, all_scores = await vector_store_service.search_document_summaries(
        search_query, str(user_id), threshold=settings.similarity_threshold
    )

    score_spread = (max(all_scores) - min(all_scores)) if len(all_scores) > 1 else 1.0
    use_filter = bool(relevant_doc_ids) and score_spread >= settings.summary_score_spread_threshold

    if use_filter:
        logger.debug("Retrieval: filtered path, doc_ids=%s, spread=%.3f", relevant_doc_ids, score_spread)
        # Layer 2+3: Search chunks filtered to relevant documents only
        retrieved_docs = await vector_store_service.search_filtered(
            search_query, str(user_id), document_ids=relevant_doc_ids, k=20
        )
    else:
        logger.debug("Retrieval: broad/fallback path, spread=%.3f, matched=%d", score_spread, len(relevant_doc_ids))
        # Broad query or no summary matches: search all user chunks
        retrieved_docs = await vector_store_service.search(search_query, str(user_id), k=20)

    # Diversify (deduplicate by document, no hard cap)
    diverse_docs = _diversify(retrieved_docs)

    # Rerank (reorder, no hard cap)
    docs = await _rerank(message, diverse_docs)
    context = _format_docs(docs)
    sources = _extract_sources(docs)

    yield {"type": "conversation_id", "conversation_id": str(conv.id)}

    await save_message(conv.id, MessageRole.user, message, session)

    default_prompt = ChatPromptTemplate.from_messages([
        ("system", SYSTEM_PROMPT),
        MessagesPlaceholder("chat_history"),
        ("human", "{question}"),
    ])
    prompt = get_prompt(settings.chat_prompt_name, fallback=default_prompt)

    llm = ChatOpenAI(
        model=settings.chat_model,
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

    # Output guardrails (PII redaction, grounding check)
    full_response = await run_output_guardrails(message, context, full_response)

    await save_message(conv.id, MessageRole.assistant, full_response, session, sources=sources)
    await _maybe_update_summary(conv, session)

    # Fire-and-forget online evaluation
    if settings.enable_online_evaluation:
        asyncio.create_task(
            evaluate_response(
                question=message,
                context=context,
                response=full_response,
            )
        )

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
