"""RAG index manager — chunking, embedding via Ollama, cosine retrieval."""

import json
import logging
import math
import pathlib
import shutil
from typing import Callable, List, Optional, Tuple

import httpx

from resources.resource_models import RAGIndex

logger = logging.getLogger(__name__)

_DATA_DIR = pathlib.Path("rag_data")


def _chunks_path(index_id: str) -> pathlib.Path:
    p = _DATA_DIR / index_id
    p.mkdir(parents=True, exist_ok=True)
    return p / "chunks.json"


def _docs_dir(index_id: str) -> pathlib.Path:
    p = _DATA_DIR / index_id / "docs"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _read_file(path: pathlib.Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        try:
            import pypdf
            reader = pypdf.PdfReader(str(path))
            return "\n".join(page.extract_text() or "" for page in reader.pages)
        except ImportError:
            logger.warning("pypdf not installed — skipping %s", path.name)
            return ""
    return path.read_text(encoding="utf-8", errors="ignore")


def _chunk_text(text: str, size: int, overlap: int) -> List[str]:
    chunks, start = [], 0
    while start < len(text):
        chunk = text[start: start + size].strip()
        if chunk:
            chunks.append(chunk)
        if start + size >= len(text):
            break
        start += size - overlap
    return chunks


def _cosine(a: List[float], b: List[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na  = math.sqrt(sum(x * x for x in a))
    nb  = math.sqrt(sum(x * x for x in b))
    return dot / (na * nb) if (na and nb) else 0.0


async def _embed(text: str, base_url: str, model: str) -> List[float]:
    async with httpx.AsyncClient(timeout=60.0) as c:
        r = await c.post(
            f"{base_url.rstrip('/')}/api/embeddings",
            json={"model": model, "prompt": text},
        )
        r.raise_for_status()
        return r.json()["embedding"]


# ── Public API ────────────────────────────────────────────────────────────────

def save_document(index_id: str, filename: str, content: bytes) -> int:
    """Persist an uploaded file and return its size in bytes."""
    dest = _docs_dir(index_id) / filename
    dest.write_bytes(content)
    return len(content)


def delete_index_data(index_id: str) -> None:
    """Remove all stored chunks and documents for an index."""
    d = _DATA_DIR / index_id
    if d.exists():
        shutil.rmtree(d, ignore_errors=True)


async def build_index(
    index: RAGIndex,
    base_url: str,
    on_progress: Optional[Callable[[str], None]] = None,
) -> Tuple[int, str]:
    """
    Embed all documents and write chunks.json.
    Returns (total_chunk_count, error_message).
    """
    def _p(msg: str) -> None:
        logger.info(msg)
        if on_progress:
            on_progress(msg)

    docs_dir = _docs_dir(index.id)
    all_chunks: list = []

    for doc in index.documents:
        doc_path = docs_dir / doc.filename
        if not doc_path.exists():
            _p(f"⚠ Not found: {doc.filename}")
            continue

        _p(f"Reading {doc.filename}…")
        text = _read_file(doc_path)
        if not text.strip():
            _p(f"⚠ No text extracted from {doc.filename}")
            continue

        raw_chunks = _chunk_text(text, index.chunk_size, index.chunk_overlap)
        _p(f"{doc.filename} → {len(raw_chunks)} chunks, embedding…")

        for i, chunk in enumerate(raw_chunks):
            try:
                emb = await _embed(chunk, base_url, index.embedding_model)
                all_chunks.append({
                    "doc_id":    doc.id,
                    "doc_name":  doc.filename,
                    "chunk_idx": i,
                    "text":      chunk,
                    "embedding": emb,
                })
            except Exception as e:
                return 0, f"Embedding error on {doc.filename} chunk {i}: {e}"

    _chunks_path(index.id).write_text(
        json.dumps(all_chunks, ensure_ascii=False), encoding="utf-8"
    )
    _p(f"✓ Done: {len(all_chunks)} chunks stored")
    return len(all_chunks), ""


async def retrieve(index: RAGIndex, query: str, base_url: str) -> List[str]:
    """Return top-k relevant chunks for a query string."""
    p = _chunks_path(index.id)
    if not p.exists():
        return []
    chunks = json.loads(p.read_text(encoding="utf-8"))
    if not chunks:
        return []

    try:
        q_emb = await _embed(query, base_url, index.embedding_model)
    except Exception as e:
        logger.error("Query embedding failed: %s", e)
        return []

    scored = sorted(
        (
            (_cosine(q_emb, c["embedding"]), c["text"], c.get("doc_name", ""))
            for c in chunks
        ),
        key=lambda x: x[0],
        reverse=True,
    )
    return [f"[{s[2]}]\n{s[1]}" for s in scored[: index.top_k]]
