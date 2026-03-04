import logging
from typing import Optional

from langchain_core.documents import Document
from langchain_openai import OpenAIEmbeddings
from langchain_qdrant import QdrantVectorStore
from qdrant_client import QdrantClient
from qdrant_client.http.models import Distance, VectorParams, Filter, FieldCondition, MatchValue

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

EMBEDDING_DIM = 1536


class VectorStoreService:
    def __init__(self):
        self._client: Optional[QdrantClient] = None
        self._embeddings: Optional[OpenAIEmbeddings] = None

    def _get_client(self) -> QdrantClient:
        if self._client is None:
            self._client = QdrantClient(
                host=settings.qdrant_host,
                port=settings.qdrant_port,
            )
        return self._client

    def _get_embeddings(self) -> OpenAIEmbeddings:
        if self._embeddings is None:
            self._embeddings = OpenAIEmbeddings(
                model="text-embedding-3-small",
                api_key=settings.openai_api_key,
            )
        return self._embeddings

    async def ensure_collection(self):
        client = self._get_client()
        if not client.collection_exists(settings.qdrant_collection):
            client.create_collection(
                collection_name=settings.qdrant_collection,
                vectors_config=VectorParams(size=EMBEDDING_DIM, distance=Distance.COSINE),
            )
            logger.info("Created Qdrant collection: %s", settings.qdrant_collection)
        else:
            logger.info("Qdrant collection already exists: %s", settings.qdrant_collection)

    async def add_documents(self, documents: list[Document]) -> None:
        client = self._get_client()
        embeddings = self._get_embeddings()
        store = QdrantVectorStore(
            client=client,
            collection_name=settings.qdrant_collection,
            embedding=embeddings,
        )
        await store.aadd_documents(documents)
        logger.info("Added %d chunks to Qdrant", len(documents))

    async def search(
        self,
        query: str,
        user_id: str,
        k: int = 10,
    ) -> list[Document]:
        client = self._get_client()
        embeddings = self._get_embeddings()
        store = QdrantVectorStore(
            client=client,
            collection_name=settings.qdrant_collection,
            embedding=embeddings,
        )
        search_filter = Filter(
            must=[FieldCondition(key="metadata.user_id", match=MatchValue(value=user_id))]
        )
        results = await store.asimilarity_search(query, k=k, filter=search_filter)
        return results

    async def delete_document(self, document_id: str) -> None:
        client = self._get_client()
        from qdrant_client.http.models import FilterSelector
        client.delete(
            collection_name=settings.qdrant_collection,
            points_selector=FilterSelector(
                filter=Filter(
                    must=[
                        FieldCondition(
                            key="metadata.document_id",
                            match=MatchValue(value=document_id),
                        )
                    ]
                )
            ),
        )

    def check_health(self) -> bool:
        try:
            self._get_client().get_collections()
            return True
        except Exception:
            return False


vector_store_service = VectorStoreService()
