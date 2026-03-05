import asyncio
import logging
from typing import Optional

from langchain_core.documents import Document as LCDocument
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class EvaluationScores(BaseModel):
    relevance: float = Field(description="How relevant the response is to the question (0-1)")
    context_utilization: float = Field(description="How well the response uses the provided context (0-1)")
    response_quality: float = Field(description="Overall quality of the response (0-1)")
    reasoning: str = Field(description="Brief reasoning for the scores")


EVAL_PROMPT = """Evaluate the following RAG response.

Question: {question}
Context provided: {context}
Response: {response}

Score each dimension from 0.0 to 1.0:
- relevance: How well does the response answer the question?
- context_utilization: How well does the response use the provided context?
- response_quality: Overall quality (clarity, accuracy, completeness)

Provide brief reasoning."""


async def evaluate_response(
    question: str,
    context: str,
    response: str,
    run_id: Optional[str] = None,
) -> Optional[EvaluationScores]:
    if not settings.enable_online_evaluation:
        return None

    try:
        llm = ChatOpenAI(
            model="gpt-4o-mini",
            api_key=settings.openai_api_key,
            temperature=0,
        )
        eval_chain = llm.with_structured_output(EvaluationScores)
        scores: EvaluationScores = await eval_chain.ainvoke(
            EVAL_PROMPT.format(question=question, context=context, response=response)
        )

        if run_id and settings.langchain_api_key:
            await _post_feedback(run_id, scores)

        logger.info(
            "Evaluation scores - relevance: %.2f, context: %.2f, quality: %.2f",
            scores.relevance,
            scores.context_utilization,
            scores.response_quality,
        )
        return scores
    except Exception as e:
        logger.warning("Online evaluation failed: %s", e)
        return None


async def _post_feedback(run_id: str, scores: EvaluationScores) -> None:
    try:
        from langsmith import Client

        client = Client()
        loop = asyncio.get_event_loop()

        for key, value in [
            ("relevance", scores.relevance),
            ("context_utilization", scores.context_utilization),
            ("response_quality", scores.response_quality),
        ]:
            await loop.run_in_executor(
                None,
                lambda k=key, v=value: client.create_feedback(
                    run_id=run_id,
                    key=k,
                    score=v,
                    comment=scores.reasoning,
                ),
            )
        logger.info("Posted evaluation feedback for run %s", run_id)
    except Exception as e:
        logger.warning("Failed to post feedback to LangSmith: %s", e)
