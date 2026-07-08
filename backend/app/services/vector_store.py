from __future__ import annotations

import chromadb
from app.config import settings
from app.services.embeddings import get_embedder

COLLECTION_NAME = "contentscript_knowledge"

_client = None
_collection = None


def _get_client() -> chromadb.PersistentClient:
    global _client
    if _client is None:
        _client = chromadb.PersistentClient(path=settings.chroma_persist_dir)
    return _client


def initialize() -> chromadb.Collection:
    global _collection
    client = _get_client()
    _collection = client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )
    return _collection


def _get_collection() -> chromadb.Collection:
    global _collection
    if _collection is not None:
        return _collection
    return initialize()


async def search(query: str, top_k: int = 8) -> list[dict]:
    embedder = get_embedder()
    query_embedding = await embedder.embed_query(query)
    collection = _get_collection()

    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=top_k,
    )

    chunks = []
    if results["documents"] and results["documents"][0]:
        for i, doc in enumerate(results["documents"][0]):
            meta = results["metadatas"][0][i] if results.get("metadatas") else {}
            dist = results["distances"][0][i] if results.get("distances") else 0
            chunks.append({
                "content": doc,
                "metadata": meta,
                "score": round(1 - dist, 4) if dist else 1.0,
            })
    return chunks


async def add_documents(
    texts: list[str],
    metadatas: list[dict] | None = None,
    ids: list[str] | None = None,
) -> None:
    embedder = get_embedder()
    embeddings = await embedder.embed_texts(texts)
    collection = _get_collection()

    if ids is None:
        import hashlib
        ids = [hashlib.md5(t.encode()).hexdigest()[:12] for t in texts]

    collection.add(
        documents=texts,
        metadatas=metadatas or [{}] * len(texts),
        embeddings=embeddings,
        ids=ids,
    )
