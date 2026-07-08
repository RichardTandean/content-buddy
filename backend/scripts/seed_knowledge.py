import asyncio
import hashlib
from langchain_text_splitters import RecursiveCharacterTextSplitter

CHUNK_SIZE = 500
CHUNK_OVERLAP = 100

KNOWLEDGE_SOURCES = {
    "hook": "app.prompts.hook",
    "body": "app.prompts.body",
    "ending": "app.prompts.ending",
    "foreshadow": "app.prompts.foreshadow",
    "visual": "app.prompts.visual",
    "format": "app.prompts.format",
}

VARIABLE_MAP = {
    "hook": "HOOK_KNOWLEDGE",
    "body": "BODY_KNOWLEDGE",
    "ending": "ENDING_KNOWLEDGE",
    "foreshadow": "FORESHADOW_KNOWLEDGE",
    "visual": "VISUAL_RULES",
    "format": "FORMAT_RULES",
}


def _load_all_knowledge() -> list[dict]:
    import importlib

    chunks = []
    for source, module_path in KNOWLEDGE_SOURCES.items():
        module = importlib.import_module(module_path)
        var_name = VARIABLE_MAP[source]
        text = getattr(module, var_name)

        splitter = RecursiveCharacterTextSplitter(
            chunk_size=CHUNK_SIZE,
            chunk_overlap=CHUNK_OVERLAP,
            separators=["\n\n## ", "\n\n", "\n### ", "\n", ". ", " "],
        )
        splits = splitter.split_text(text)

        for i, split in enumerate(splits):
            content_id = hashlib.md5(split.encode()).hexdigest()[:12]
            chunks.append({
                "id": f"{source}_{i}_{content_id}",
                "content": split,
                "metadata": {
                    "source": source,
                    "chunk_index": i,
                    "total_chunks": len(splits),
                },
            })

    return chunks


async def seed():
    from app.services.embeddings import get_embedder
    from app.services.vector_store import initialize, _get_collection

    collection = initialize()
    existing = collection.count()
    if existing > 0:
        print(f"Collection already has {existing} chunks — clearing before re-seeding")
        all_ids = collection.get()["ids"]
        if all_ids:
            collection.delete(ids=all_ids)

    chunks = _load_all_knowledge()
    print(f"Loaded {len(chunks)} chunks from {len(KNOWLEDGE_SOURCES)} sources")

    embedder = get_embedder()
    texts = [c["content"] for c in chunks]
    metadatas = [c["metadata"] for c in chunks]
    ids = [c["id"] for c in chunks]

    embeddings = await embedder.embed_texts(texts)

    collection.add(
        documents=texts,
        metadatas=metadatas,
        embeddings=embeddings,
        ids=ids,
    )

    print(f"Seeded {len(chunks)} chunks into '{collection.name}'")
    for source in KNOWLEDGE_SOURCES:
        count = sum(1 for c in chunks if c["metadata"]["source"] == source)
        print(f"  {source}: {count} chunks")


if __name__ == "__main__":
    asyncio.run(seed())
