import hashlib
import logging
from typing import Optional

from langchain_core.documents import Document
from langchain_openai import OpenAIEmbeddings
from langchain_qdrant import QdrantVectorStore
from qdrant_client.http.models import Filter, FieldCondition, MatchValue, MatchAny

from app.config import get_settings
from app.repositories.qdrant_repository import qdrant_repository

logger = logging.getLogger(__name__)
settings = get_settings()

EMBEDDING_DIM = 1536


class VectorStoreService:
    def __init__(self):
        self._embeddings: Optional[OpenAIEmbeddings] = None

    def _get_embeddings(self) -> OpenAIEmbeddings:
        if self._embeddings is None:
            self._embeddings = OpenAIEmbeddings(
                model=settings.embedding_model,
                api_key=settings.openai_api_key,
            )
        return self._embeddings

    def _get_store(self) -> QdrantVectorStore:
        return QdrantVectorStore(
            client=qdrant_repository._get_client(),
            collection_name=settings.qdrant_collection,
            embedding=self._get_embeddings(),
        )

    async def ensure_collection(self):
        qdrant_repository.ensure_collection(settings.qdrant_collection, EMBEDDING_DIM)

    async def add_documents(self, documents: list[Document]) -> None:
        store = self._get_store()
        await store.aadd_documents(documents)
        logger.info("Added %d chunks to Qdrant", len(documents))

    async def search(
        self,
        query: str,
        user_id: str,
        k: int = 10,
    ) -> list[Document]:
        store = self._get_store()
        search_filter = Filter(
            must=[FieldCondition(key="metadata.user_id", match=MatchValue(value=user_id))]
        )
        results = await store.asimilarity_search(query, k=k, filter=search_filter)
        return results

    async def search_with_scores(
        self,
        query: str,
        user_id: str,
        k: int = 10,
    ) -> list[tuple[Document, float]]:
        store = self._get_store()
        search_filter = Filter(
            must=[FieldCondition(key="metadata.user_id", match=MatchValue(value=user_id))]
        )
        results = await store.asimilarity_search_with_score(query, k=k, filter=search_filter)
        return results

    async def delete_document(self, document_id: str) -> None:
        qdrant_repository.delete_by_filter(
            settings.qdrant_collection,
            Filter(
                must=[
                    FieldCondition(
                        key="metadata.document_id",
                        match=MatchValue(value=document_id),
                    )
                ]
            ),
        )
        await self.delete_document_summary(document_id)

    async def ensure_summary_collection(self):
        qdrant_repository.ensure_summary_collection(settings.qdrant_summary_collection, EMBEDDING_DIM)

    async def upsert_document_summary(
        self, document_id: str, user_id: str, summary_text: str
    ) -> None:
        embeddings = self._get_embeddings()
        vector = await embeddings.aembed_query(summary_text)
        point_id = hashlib.md5(document_id.encode()).hexdigest()
        qdrant_repository.upsert_summary_point(
            collection_name=settings.qdrant_summary_collection,
            point_id=point_id,
            vector=vector,
            payload={
                "document_id": document_id,
                "user_id": user_id,
                "summary_text": summary_text,
            },
        )
        logger.info("Upserted document summary for %s", document_id)

    async def delete_document_summary(self, document_id: str) -> None:
        qdrant_repository.delete_summary_point(
            settings.qdrant_summary_collection, document_id
        )

    async def search_document_summaries(
        self, query: str, user_id: str, threshold: float = 0.3
    ) -> tuple[list[str], list[float]]:
        await self.ensure_summary_collection()
        embeddings = self._get_embeddings()
        vector = await embeddings.aembed_query(query)
        scored_points = qdrant_repository.search_summaries(
            collection_name=settings.qdrant_summary_collection,
            query_vector=vector,
            user_id=user_id,
        )
        all_scores = [point.score for point in scored_points]
        filtered_ids = [
            point.payload["document_id"]
            for point in scored_points
            if point.score >= threshold
        ]
        return filtered_ids, all_scores

    async def search_filtered(
        self,
        query: str,
        user_id: str,
        document_ids: list[str],
        k: int = 20,
    ) -> list[Document]:
        store = self._get_store()
        search_filter = Filter(
            must=[
                FieldCondition(key="metadata.user_id", match=MatchValue(value=user_id)),
                FieldCondition(
                    key="metadata.document_id", match=MatchAny(any=document_ids)
                ),
            ]
        )
        return await store.asimilarity_search(query, k=k, filter=search_filter)

    def check_health(self) -> bool:
        return qdrant_repository.health_check()


vector_store_service = VectorStoreService()
