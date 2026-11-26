import uuid
from qdrant_client import QdrantClient
from qdrant_client.models import (Distance, FieldCondition, Filter, MatchAny,
                                  MatchValue, PointStruct, VectorParams)
from .config import get_settings
from .models import Chunk

COLLECTION = "chunks"


class VectorStore:
    def __init__(self):
        settings = get_settings()
        if settings.qdrant_url:
            self.client = QdrantClient(url=settings.qdrant_url)
        else:
            self.client = QdrantClient(path=settings.qdrant_path)
        if self.client.collection_exists(COLLECTION):
            info = self.client.get_collection(COLLECTION)
            existing_dim = info.config.params.vectors.size
            if existing_dim != settings.embedding_dim:
                self.client.delete_collection(COLLECTION)
        if not self.client.collection_exists(COLLECTION):
            self.client.create_collection(
                collection_name=COLLECTION,
                vectors_config=VectorParams(size=settings.embedding_dim,
                                            distance=Distance.COSINE))

    @staticmethod
    def point_id(chunk_id: str) -> str:
        return str(uuid.uuid5(uuid.NAMESPACE_URL, chunk_id))

    def upsert(self, chunks: list[Chunk], vectors: list[list[float]]):
        self.client.upsert(collection_name=COLLECTION, points=[
            PointStruct(id=self.point_id(c.chunk_id), vector=v,
                        payload={"chunk_id": c.chunk_id, "doc_id": c.doc_id})
            for c, v in zip(chunks, vectors)])

    def search(self, vector: list[float], top_k: int,
               doc_ids: list[str] | None = None) -> list[tuple[str, float]]:
        query_filter = None
        if doc_ids:
            query_filter = Filter(must=[FieldCondition(
                key="doc_id", match=MatchAny(any=doc_ids))])
        result = self.client.query_points(
            collection_name=COLLECTION, query=vector, limit=top_k,
            query_filter=query_filter, with_payload=True)
        return [(p.payload["chunk_id"], p.score) for p in result.points]

    def delete_doc(self, doc_id: str):
        self.client.delete(collection_name=COLLECTION, points_selector=Filter(
            must=[FieldCondition(key="doc_id", match=MatchValue(value=doc_id))]))


vectorstore = VectorStore()
