import logging
from typing import Optional

from qdrant_client import QdrantClient
from qdrant_client.http.models import (
    Distance,
    VectorParams,
    Filter,
    FieldCondition,
    FilterSelector,
    MatchValue,
    MatchAny,
    PointStruct,
    ScrollResult,
    ScoredPoint,
)

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class QdrantRepository:
    def __init__(self, host: Optional[str] = None, port: Optional[int] = None):
        self._client: Optional[QdrantClient] = None
        self._host = host or settings.qdrant_host
        self._port = port or settings.qdrant_port

    def _get_client(self) -> QdrantClient:
        if self._client is None:
            self._client = QdrantClient(host=self._host, port=self._port)
        return self._client

    def ensure_collection(
        self, collection_name: str, vector_size: int, distance: Distance = Distance.COSINE
    ) -> None:
        client = self._get_client()
        if not client.collection_exists(collection_name):
            client.create_collection(
                collection_name=collection_name,
                vectors_config=VectorParams(size=vector_size, distance=distance),
            )
            logger.info("Created Qdrant collection: %s", collection_name)
        else:
            logger.info("Qdrant collection already exists: %s", collection_name)

    def delete_collection(self, collection_name: str) -> None:
        client = self._get_client()
        if client.collection_exists(collection_name):
            client.delete_collection(collection_name)
            logger.info("Deleted Qdrant collection: %s", collection_name)

    def upsert_points(self, collection_name: str, points: list[PointStruct]) -> None:
        client = self._get_client()
        client.upsert(collection_name=collection_name, points=points)
        logger.info("Upserted %d points to %s", len(points), collection_name)

    def delete_by_filter(self, collection_name: str, filter_: Filter) -> None:
        client = self._get_client()
        client.delete(
            collection_name=collection_name,
            points_selector=FilterSelector(filter=filter_),
        )

    def scroll_points(
        self,
        collection_name: str,
        filter_: Optional[Filter] = None,
        limit: int = 100,
        offset: Optional[str] = None,
    ) -> ScrollResult:
        client = self._get_client()
        return client.scroll(
            collection_name=collection_name,
            scroll_filter=filter_,
            limit=limit,
            offset=offset,
        )

    def search_with_filter(
        self,
        collection_name: str,
        query_vector: list[float],
        filter_: Optional[Filter] = None,
        limit: int = 10,
    ) -> list[ScoredPoint]:
        client = self._get_client()
        return client.query_points(
            collection_name=collection_name,
            query=query_vector,
            query_filter=filter_,
            limit=limit,
        ).points

    def ensure_summary_collection(
        self, collection_name: str, vector_size: int, distance: Distance = Distance.COSINE
    ) -> None:
        self.ensure_collection(collection_name, vector_size, distance)

    def upsert_summary_point(
        self, collection_name: str, point_id: str, vector: list[float], payload: dict
    ) -> None:
        client = self._get_client()
        client.upsert(
            collection_name=collection_name,
            points=[PointStruct(id=point_id, vector=vector, payload=payload)],
        )
        logger.info("Upserted summary point %s to %s", point_id, collection_name)

    def delete_summary_point(self, collection_name: str, document_id: str) -> None:
        self.delete_by_filter(
            collection_name,
            Filter(
                must=[FieldCondition(key="document_id", match=MatchValue(value=document_id))]
            ),
        )
        logger.info("Deleted summary point for document %s from %s", document_id, collection_name)

    def search_summaries(
        self,
        collection_name: str,
        query_vector: list[float],
        user_id: str,
        limit: int = 100,
    ) -> list[ScoredPoint]:
        return self.search_with_filter(
            collection_name=collection_name,
            query_vector=query_vector,
            filter_=Filter(
                must=[FieldCondition(key="user_id", match=MatchValue(value=user_id))]
            ),
            limit=limit,
        )

    def health_check(self) -> bool:
        try:
            self._get_client().get_collections()
            return True
        except Exception:
            return False


qdrant_repository = QdrantRepository()
