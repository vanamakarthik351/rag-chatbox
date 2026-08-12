"""
library.py — Multi-document "course library" support, scoped per account.

The list of documents in a user's library is derived by scanning the
distinct (file_hash, source) pairs stored as chunk metadata in Chroma,
filtered to that user's "owner" tag. One source of truth, no sync bugs,
and one account never sees another's documents.
"""
import config
from ingest import get_collection


def list_library(owner: str = config.DEFAULT_OWNER) -> list[dict]:
    """Return one entry per distinct document owned by `owner`.

    Each entry: {file_hash, source, chunk_count, page_count}
    """
    collection = get_collection()
    if collection.count() == 0:
        return []

    result = collection.get(where={"owner": owner}, include=["metadatas"])

    seen = {}
    for meta in result["metadatas"]:
        file_hash = meta["file_hash"]
        if file_hash not in seen:
            seen[file_hash] = {
                "file_hash": file_hash,
                "source": meta["source"],
                "chunk_count": 0,
                "pages": set(),
            }
        seen[file_hash]["chunk_count"] += 1
        seen[file_hash]["pages"].add(meta["page"])

    library = [
        {
            "file_hash": entry["file_hash"],
            "source": entry["source"],
            "chunk_count": entry["chunk_count"],
            "page_count": len(entry["pages"]),
        }
        for entry in seen.values()
    ]
    library.sort(key=lambda d: d["source"].lower())
    return library


def remove_document(file_hash: str, owner: str = config.DEFAULT_OWNER) -> int:
    """Delete every chunk belonging to one document owned by `owner`.
    Returns the number of chunks removed."""
    collection = get_collection()
    existing = collection.get(where={"$and": [{"file_hash": file_hash}, {"owner": owner}]})
    ids = existing["ids"]
    if ids:
        collection.delete(ids=ids)
    return len(ids)
