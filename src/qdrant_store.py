from __future__ import annotations

from qdrant_client import QdrantClient
from qdrant_client.http import models as qm

from .config import settings


def get_qdrant_client() -> QdrantClient:
    if settings.qdrant_url:
        return QdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key)
    return QdrantClient(path=settings.qdrant_path)


def ensure_collection(client: QdrantClient, vector_size: int) -> None:
    collections = client.get_collections().collections
    exists = any(c.name == settings.qdrant_collection for c in collections)
    if exists:
        return

    client.create_collection(
        collection_name=settings.qdrant_collection,
        vectors_config=qm.VectorParams(size=vector_size, distance=qm.Distance.COSINE),
    )


def upsert_points(
    client: QdrantClient,
    points: list[qm.PointStruct],
) -> None:
    if not points:
        return

    client.upsert(collection_name=settings.qdrant_collection, points=points)
