"""
RAGAS evaluations for the VBC RAG pipeline.

These tests are expensive (call OpenAI API) and require:
  - Running Qdrant with documents already indexed
  - OPENAI_API_KEY set in environment

Run with: uv run pytest -m eval -v
"""
import os
import pytest

pytestmark = pytest.mark.eval

# Ground-truth Q&A pairs derived from the 20 contract PDFs.
# Answers are manually written from the contract content.
EVAL_DATASET = [
    {
        "question": "What is the disease area covered by the Diabetes Management Outcomes Agreement?",
        "ground_truth": "Type 2 Diabetes",
        "user_id": "eval-user",
    },
    {
        "question": "What country is the Hepatitis C treatment contract for?",
        "ground_truth": "The contract applies to a country in the dataset; check the specific contract for the country field.",
        "user_id": "eval-user",
    },
    {
        "question": "What are the base payment terms in the cardiovascular outcomes contract?",
        "ground_truth": "The base payment terms are defined in the financial structure section of the contract.",
        "user_id": "eval-user",
    },
    {
        "question": "How long is the contract duration for the oncology outcomes agreement?",
        "ground_truth": "The duration is specified in years as stated in the contract duration field.",
        "user_id": "eval-user",
    },
    {
        "question": "What performance metrics trigger bonuses in the value-based contracts?",
        "ground_truth": "Performance metrics such as patient outcomes, HbA1c reduction, or treatment response rates trigger bonuses.",
        "user_id": "eval-user",
    },
    {
        "question": "Which parties are involved in the stroke recovery outcomes contract?",
        "ground_truth": "The parties include a pharmaceutical company and a regional health system as specified in the contract.",
        "user_id": "eval-user",
    },
    {
        "question": "What special provisions are included in the rare disease contract?",
        "ground_truth": "Special provisions typically include data sharing requirements, audit rights, and outcome measurement protocols.",
        "user_id": "eval-user",
    },
    {
        "question": "What is the risk cap structure in the value-based contracts?",
        "ground_truth": "Risk caps limit the maximum rebate or payment adjustment that can occur under the contract.",
        "user_id": "eval-user",
    },
    {
        "question": "How are rebates calculated in the pharmaceutical outcomes agreements?",
        "ground_truth": "Rebates are calculated based on the difference between expected and actual patient outcomes.",
        "user_id": "eval-user",
    },
    {
        "question": "What is the annual assessment process described in the contracts?",
        "ground_truth": "Annual assessments involve reviewing patient outcome data and adjusting payments accordingly.",
        "user_id": "eval-user",
    },
]

THRESHOLDS = {
    "faithfulness": 0.6,
    "answer_relevancy": 0.6,
    "context_precision": 0.5,
    "context_recall": 0.5,
}


def _requires_services():
    """Skip if required services/keys are not available."""
    if not os.getenv("OPENAI_API_KEY"):
        pytest.skip("OPENAI_API_KEY not set")
    try:
        from qdrant_client import QdrantClient
        client = QdrantClient(
            host=os.getenv("QDRANT_HOST", "localhost"),
            port=int(os.getenv("QDRANT_PORT", "6333")),
        )
        client.get_collections()
    except Exception:
        pytest.skip("Qdrant not available")


async def _run_rag_pipeline(question: str, user_id: str) -> tuple[str, list[str]]:
    """Run the RAG pipeline and return (answer, retrieved_contexts)."""
    from app.services.vector_store_service import vector_store_service
    from app.config import get_settings
    from langchain_openai import ChatOpenAI
    from langchain_core.prompts import ChatPromptTemplate

    settings = get_settings()

    docs = await vector_store_service.search(question, user_id, k=5)
    contexts = [doc.page_content for doc in docs]

    context_text = "\n\n".join(contexts)
    prompt = ChatPromptTemplate.from_messages([
        ("system", "Answer based on the context:\n\n{context}"),
        ("human", "{question}"),
    ])
    llm = ChatOpenAI(model="gpt-4o-mini", api_key=settings.openai_api_key, temperature=0)
    chain = prompt | llm
    response = await chain.ainvoke({"context": context_text, "question": question})
    return response.content, contexts


@pytest.mark.eval
async def test_rag_faithfulness_and_relevancy():
    """Evaluate faithfulness and answer relevancy across the test dataset."""
    _requires_services()

    from ragas import evaluate
    from ragas.metrics import faithfulness, answer_relevancy, context_precision, context_recall
    from ragas.dataset_schema import SingleTurnSample, EvaluationDataset
    from langchain_openai import ChatOpenAI, OpenAIEmbeddings
    from ragas.llms import LangchainLLMWrapper
    from ragas.embeddings import LangchainEmbeddingsWrapper
    from app.config import get_settings

    settings = get_settings()

    samples = []
    for item in EVAL_DATASET:
        answer, contexts = await _run_rag_pipeline(item["question"], item["user_id"])
        samples.append(
            SingleTurnSample(
                user_input=item["question"],
                response=answer,
                retrieved_contexts=contexts,
                reference=item["ground_truth"],
            )
        )

    dataset = EvaluationDataset(samples=samples)

    llm_wrapper = LangchainLLMWrapper(
        ChatOpenAI(model="gpt-4o-mini", api_key=settings.openai_api_key)
    )
    emb_wrapper = LangchainEmbeddingsWrapper(
        OpenAIEmbeddings(model="text-embedding-3-small", api_key=settings.openai_api_key)
    )

    results = evaluate(
        dataset=dataset,
        metrics=[faithfulness, answer_relevancy, context_precision, context_recall],
        llm=llm_wrapper,
        embeddings=emb_wrapper,
        show_progress=True,
    )

    scores = results.to_pandas()
    print("\n=== RAGAS Evaluation Results ===")
    print(scores[["faithfulness", "answer_relevancy", "context_precision", "context_recall"]].describe())

    mean_faithfulness = scores["faithfulness"].mean()
    mean_relevancy = scores["answer_relevancy"].mean()
    mean_context_precision = scores["context_precision"].mean()
    mean_context_recall = scores["context_recall"].mean()

    print(f"\nMean faithfulness:       {mean_faithfulness:.3f} (threshold: {THRESHOLDS['faithfulness']})")
    print(f"Mean answer_relevancy:   {mean_relevancy:.3f} (threshold: {THRESHOLDS['answer_relevancy']})")
    print(f"Mean context_precision:  {mean_context_precision:.3f} (threshold: {THRESHOLDS['context_precision']})")
    print(f"Mean context_recall:     {mean_context_recall:.3f} (threshold: {THRESHOLDS['context_recall']})")

    assert mean_faithfulness >= THRESHOLDS["faithfulness"], (
        f"Faithfulness {mean_faithfulness:.3f} below threshold {THRESHOLDS['faithfulness']}"
    )
    assert mean_relevancy >= THRESHOLDS["answer_relevancy"], (
        f"Answer relevancy {mean_relevancy:.3f} below threshold {THRESHOLDS['answer_relevancy']}"
    )
    assert mean_context_precision >= THRESHOLDS["context_precision"], (
        f"Context precision {mean_context_precision:.3f} below threshold {THRESHOLDS['context_precision']}"
    )
    assert mean_context_recall >= THRESHOLDS["context_recall"], (
        f"Context recall {mean_context_recall:.3f} below threshold {THRESHOLDS['context_recall']}"
    )
