"""Qdrant Cloud vector-search client (replaces FAISS service).
Used by personnel registration and live recognition.
"""
import logging
import os
from typing import List, Optional

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    PointStruct,
    VectorParams,
    Filter,
    FieldCondition,
    MatchValue,
)

logger = logging.getLogger("ibvap.face.qdrant_client")

QDRANT_URL = os.environ.get("IBVAP_QDRANT_URL", "http://localhost:6333")
QDRANT_API_KEY = os.environ.get("IBVAP_QDRANT_API_KEY", "")
COLLECTION_NAME = os.environ.get("IBVAP_QDRANT_COLLECTION", "face_embeddings")
EMBED_DIM = 512

_client: Optional[QdrantClient] = None


def _get_client() -> QdrantClient:
    global _client
    if _client is None:
        kwargs = {"url": QDRANT_URL, "timeout": 5.0, "check_compatibility": False}
        if QDRANT_API_KEY:
            kwargs["api_key"] = QDRANT_API_KEY
        _client = QdrantClient(**kwargs)
        _ensure_collection()
    return _client


def _ensure_collection():
    client = _client
    collections = [c.name for c in client.get_collections().collections]
    if COLLECTION_NAME not in collections:
        client.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=VectorParams(size=EMBED_DIM, distance=Distance.COSINE),
        )
        logger.info("Created Qdrant collection '%s'", COLLECTION_NAME)


def add_vector(vector_id: str, embedding) -> bool:
    try:
        client = _get_client()
        point = PointStruct(
            id=_stable_int_id(vector_id),
            vector=list(map(float, embedding)),
            payload={"vector_id": vector_id},
        )
        client.upsert(collection_name=COLLECTION_NAME, points=[point])
        return True
    except Exception as e:
        logger.error("Qdrant add_vector failed for %s: %s", vector_id, e)
        return False


def remove_vector(vector_id: str) -> bool:
    try:
        client = _get_client()
        client.delete(
            collection_name=COLLECTION_NAME,
            points_selector=[_stable_int_id(vector_id)],
        )
        return True
    except Exception as e:
        logger.error("Qdrant remove_vector failed for %s: %s", vector_id, e)
        return False


def search(embedding, top_k: int = 1) -> Optional[List[dict]]:
    try:
        client = _get_client()
        results = client.query_points(
            collection_name=COLLECTION_NAME,
            query=list(map(float, embedding)),
            limit=top_k,
        )
        return [
            {"vector_id": hit.payload["vector_id"], "score": hit.score}
            for hit in results.points
        ]
    except Exception as e:
        logger.error("Qdrant search failed: %s", e)
        return None


def _stable_int_id(vector_id: str) -> int:
    """Derive a stable positive integer from the string vector_id for use as Qdrant point ID."""
    import hashlib
    return int(hashlib.sha256(vector_id.encode()).hexdigest()[:15], 16)
