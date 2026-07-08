import asyncio
import hashlib
import os
import sys
from langchain_text_splitters import RecursiveCharacterTextSplitter

CHUNK_SIZE = 800
CHUNK_OVERLAP = 150


def extract_pdf_text(filepath: str) -> list[dict]:
    import pdfplumber

    pages = []
    with pdfplumber.open(filepath) as pdf:
        for i, page in enumerate(pdf.pages):
            text = page.extract_text()
            if text:
                text = text.strip()
                lines = []
                for line in text.split("\n"):
                    line = line.strip()
                    if not line:
                        continue
                    if len(line) < 4 and line.isdigit():
                        continue
                    if line.startswith(("Copyright", "All rights reserved", "www.", "http://")):
                        continue
                    lines.append(line)

                cleaned = "\n".join(lines)
                if len(cleaned) > 20:
                    pages.append({"page": i + 1, "text": cleaned})

    return pages


def chunk_pages(pages: list[dict], source_name: str, type_label: str = "book") -> list[dict]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        separators=["\n\n", "\n", ". ", " ", ""],
    )

    chunks = []
    file_hash = hashlib.md5(source_name.encode()).hexdigest()[:8]

    for page_info in pages:
        page_num = page_info["page"]
        text = page_info["text"]
        splits = splitter.split_text(text)

        for i, split in enumerate(splits):
            content_id = hashlib.md5(split.encode()).hexdigest()[:12]
            chunks.append({
                "id": f"pdf_{file_hash}_p{page_num}_c{i}_{content_id}",
                "content": split,
                "metadata": {
                    "source": source_name,
                    "type": type_label,
                    "page": page_num,
                    "chunk_index": i,
                },
            })

    return chunks


async def ingest_path(input_path: str, type_label: str = "book"):
    path = os.path.abspath(input_path)

    if os.path.isdir(path):
        pdf_files = sorted(
            f for f in os.listdir(path) if f.lower().endswith(".pdf")
        )
        if not pdf_files:
            print(f"No PDFs found in {path}/")
            sys.exit(1)

        print(f"Found {len(pdf_files)} PDFs in {path}/")
        total_all = 0
        for i, filename in enumerate(pdf_files, 1):
            filepath = os.path.join(path, filename)
            n = await ingest_single(filepath, type_label=type_label)
            total_all += n
            print(f"  [{i}/{len(pdf_files)}] {filename}: {n} chunks")
        print(f"\nTotal: {total_all} chunks from {len(pdf_files)} PDFs")
    elif os.path.isfile(path):
        await ingest_single(path, type_label=type_label)
    else:
        print(f"Path not found: {input_path}")
        sys.exit(1)


async def ingest_single(filepath: str, type_label: str = "book") -> int:
    from app.services.embeddings import get_embedder
    from app.services.vector_store import initialize

    source_name = os.path.basename(filepath)
    pages = extract_pdf_text(filepath)
    if not pages:
        print(f"  (no text extracted from {source_name})")
        return 0

    chunks = chunk_pages(pages, source_name, type_label)

    embedder = get_embedder()
    collection = initialize()

    texts = [c["content"] for c in chunks]
    metadatas = [c["metadata"] for c in chunks]
    ids = [c["id"] for c in chunks]

    embeddings = await embedder.embed_texts(texts)

    existing_ids = set(collection.get()["ids"]) if collection.count() > 0 else set()
    new = [(t, m, e, cid) for t, m, e, cid in zip(texts, metadatas, embeddings, ids) if cid not in existing_ids]

    if new:
        t, m, e, i = zip(*new)
        collection.add(documents=list(t), metadatas=list(m), embeddings=list(e), ids=list(i))

    return len(new) if new else 0


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print("Usage: PYTHONPATH=. python scripts/ingest_pdf.py <path/to/file.pdf|directory/>")
        print("       PYTHONPATH=. python scripts/ingest_pdf.py knowledge/mega-creator/")
        sys.exit(0)

    type_label = sys.argv[2] if len(sys.argv) > 2 else "book"
    asyncio.run(ingest_path(sys.argv[1], type_label=type_label))
