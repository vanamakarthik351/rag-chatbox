"""
retrieve.py — Embed the question, run a vector search, format results as labeled context.

This is the "query pipeline": runs once per chat message, flashcard batch, quiz
batch, or notes-generation request.
"""
import config
from ingest import embed_texts, get_collection


def get_relevant_chunks(question: str, file_hashes, owner: str = config.DEFAULT_OWNER, top_k: int = None) -> list[dict]:
    """Return the top-k chunks most relevant to `question`, restricted to one or
    more documents AND to `owner`.

    `file_hashes` accepts either a single hash (str) or a list of hashes -- the
    latter is what powers the multi-document "course library" mode.

    The `owner` filter is what actually enforces per-account privacy: file_hash
    alone is content-based, so two different accounts uploading the exact same
    PDF would otherwise collide. Every query is scoped to both file_hash AND
    owner, so one account's documents are never visible to another's.
    """
    top_k = top_k or config.TOP_K
    if isinstance(file_hashes, str):
        file_hashes = [file_hashes]
    if not file_hashes:
        return []

    query_embedding = embed_texts([question])[0]

    collection = get_collection()
    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=top_k,
        where={"$and": [{"file_hash": {"$in": file_hashes}}, {"owner": owner}]},
    )

    ids = results.get("ids", [[]])[0]
    docs = results.get("documents", [[]])[0]
    metas = results.get("metadatas", [[]])[0]
    dists = results.get("distances", [[]])[0]

    chunks = []
    for i in range(len(ids)):
        chunks.append({
            "chunk_id": ids[i],
            "text": docs[i],
            "page": metas[i]["page"],
            "source": metas[i]["source"],
            "distance": dists[i],
        })
    return chunks


def format_context(chunks: list[dict]) -> str:
    """Turn retrieved chunks into the labeled context block the LLM prompt expects.

    Single-document sessions keep the original "[Page X]: text" format. When
    chunks span more than one document, the source filename is included too
    so citations can disambiguate which document a page number refers to.
    """
    if not chunks:
        return ""

    sources = {c["source"] for c in chunks}
    if len(sources) <= 1:
        return "\n\n".join(f"[Page {c['page']}]: {c['text']}" for c in chunks)
    return "\n\n".join(f"[{c['source']} — Page {c['page']}]: {c['text']}" for c in chunks)
