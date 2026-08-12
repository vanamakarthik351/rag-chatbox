"""
ingest.py — Upload -> extract -> chunk -> embed -> store

This is the "indexing pipeline": turning a PDF into searchable chunks in Chroma.
Every chunk is tagged with an "owner" (the logged-in username) so each
account has its own private library, even if two users upload the exact
same file. Re-uploading a file that a given owner has already indexed
(same content hash, same owner) is a no-op -- no wasted re-embedding.
"""
import hashlib
import uuid

import chromadb
import fitz  # PyMuPDF

import config

try:
    from langchain_text_splitters import RecursiveCharacterTextSplitter
except ImportError:  # older langchain versions ship the splitter under langchain.text_splitter
    from langchain.text_splitter import RecursiveCharacterTextSplitter


# ---------------------------------------------------------------------------
# Chroma client / collection
# ---------------------------------------------------------------------------
_client = None  # lazy singleton, avoids re-opening the DB file on every call


def get_chroma_client():
    global _client
    if _client is None:
        _client = chromadb.PersistentClient(path=str(config.CHROMA_DIR))
    return _client


def get_collection():
    client = get_chroma_client()
    # cosine + hnsw = approximate nearest neighbor search, not brute force
    return client.get_or_create_collection(
        name=config.COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )


# ---------------------------------------------------------------------------
# Dedup
# ---------------------------------------------------------------------------
def hash_file(file_bytes: bytes) -> str:
    """Content hash used to detect files that are already indexed."""
    return hashlib.sha256(file_bytes).hexdigest()


def is_already_indexed(file_hash: str, owner: str) -> bool:
    """Dedup is scoped per-owner: if two different accounts upload the same
    file, each still gets their own indexed copy, so removing one account's
    document never affects another's."""
    collection = get_collection()
    existing = collection.get(
        where={"$and": [{"file_hash": file_hash}, {"owner": owner}]}, limit=1
    )
    return len(existing["ids"]) > 0


# ---------------------------------------------------------------------------
# Extraction
# ---------------------------------------------------------------------------
def extract_pages(file_bytes: bytes) -> list[dict]:
    """Extract text per page. Page identity is preserved -- never flattened into one blob."""
    doc = fitz.open(stream=file_bytes, filetype="pdf")
    pages = []
    for page_number, page in enumerate(doc, start=1):
        text = page.get_text().strip()
        if text:
            pages.append({"page_number": page_number, "text": text})
    doc.close()
    return pages


# ---------------------------------------------------------------------------
# Chunking
# ---------------------------------------------------------------------------
def chunk_pages(pages: list[dict], source_filename: str, file_hash: str) -> list[dict]:
    """Split each page's text into overlapping chunks, tagging each with its page number.

    Splitting is done per-page (not on the concatenated document), which is what
    keeps every chunk attached to exactly one page number for citation purposes.
    """
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=config.CHUNK_SIZE,
        chunk_overlap=config.CHUNK_OVERLAP,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    chunks = []
    for page in pages:
        for chunk_text in splitter.split_text(page["text"]):
            chunks.append({
                "chunk_id": str(uuid.uuid4()),
                "chunk_text": chunk_text,
                "page": page["page_number"],
                "source": source_filename,
                "file_hash": file_hash,
            })
    return chunks


# ---------------------------------------------------------------------------
# Embeddings
# ---------------------------------------------------------------------------
_embedder = None  # lazy singleton so the model loads once per process, not once per call


def embed_texts(texts: list[str]) -> list[list[float]]:
    global _embedder
    if config.EMBEDDING_PROVIDER == "local":
        if _embedder is None:
            from sentence_transformers import SentenceTransformer
            _embedder = SentenceTransformer(config.LOCAL_EMBEDDING_MODEL)
        return _embedder.encode(texts, show_progress_bar=False, batch_size=32).tolist()
    else:
        import openai
        if _embedder is None:
            _embedder = openai.OpenAI()
        response = _embedder.embeddings.create(model=config.OPENAI_EMBEDDING_MODEL, input=texts)
        return [item.embedding for item in response.data]


# ---------------------------------------------------------------------------
# Full pipeline
# ---------------------------------------------------------------------------
def ingest_pdf(file_bytes: bytes, source_filename: str, owner: str = config.DEFAULT_OWNER) -> dict:
    """
    Run the full indexing pipeline for one PDF, scoped to `owner`, and return
    a summary dict:
      {"status": "indexed", "pages": N, "chunks": N, "file_hash": ...}
      {"status": "skipped", "reason": "already indexed", "file_hash": ...}
      {"status": "error", "reason": "..."}
    """
    file_hash = hash_file(file_bytes)

    if is_already_indexed(file_hash, owner):
        return {"status": "skipped", "reason": "already indexed", "file_hash": file_hash}

    pages = extract_pages(file_bytes)
    if not pages:
        return {
            "status": "error",
            "reason": "No extractable text found. This may be a scanned/image-only PDF "
                      "(OCR fallback is a Phase 2 feature — see build spec).",
        }

    chunks = chunk_pages(pages, source_filename, file_hash)
    if not chunks:
        return {"status": "error", "reason": "Text was extracted but chunking produced no chunks."}

    embeddings = embed_texts([c["chunk_text"] for c in chunks])

    collection = get_collection()
    collection.add(
        ids=[c["chunk_id"] for c in chunks],
        embeddings=embeddings,
        documents=[c["chunk_text"] for c in chunks],
        metadatas=[
            {
                "page": c["page"],
                "source": c["source"],
                "chunk_id": c["chunk_id"],
                "file_hash": c["file_hash"],  # needed to scope retrieval to one document
                "owner": owner,               # needed to scope retrieval to one account
            }
            for c in chunks
        ],
    )

    return {
        "status": "indexed",
        "pages": len(pages),
        "chunks": len(chunks),
        "file_hash": file_hash,
    }
