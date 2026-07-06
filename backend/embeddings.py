"""
Sortify — Local Embedding Engine
Uses sentence-transformers (all-MiniLM-L6-v2) to embed file content.
Caches embeddings by file hash so re-runs are fast and idempotent.
No network calls after the first model download.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

from .models import FileDocument

CACHE_FILE = Path(__file__).parent.parent / "embeddings_cache.json"
MODEL_NAME = "all-MiniLM-L6-v2"

# Lazy-loaded globals
_model = None
_cache: dict[str, list[float]] = {}
_cache_dirty = False


def _load_model():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer(MODEL_NAME)
    return _model


def _load_cache():
    global _cache
    if CACHE_FILE.exists():
        try:
            _cache = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            _cache = {}
    return _cache


def _save_cache():
    try:
        CACHE_FILE.write_text(
            json.dumps(_cache, separators=(",", ":")),
            encoding="utf-8",
        )
    except Exception:  # noqa: BLE001
        pass


def embed_documents(
    docs: list[FileDocument],
    progress_callback=None,
) -> list[FileDocument]:
    """
    Embed each FileDocument in-place.
    Uses cached embeddings where available (keyed by file_hash).
    *progress_callback(done, total)* is called after each embedding.
    """
    _load_cache()
    model = _load_model()

    texts_to_embed: list[tuple[int, str]] = []   # (doc_index, text)

    for i, doc in enumerate(docs):
        cache_key = doc.file_hash
        if cache_key and cache_key in _cache:
            doc.embedding = _cache[cache_key]
        else:
            # Build embedding input: filename gives a weak context signal
            text = f"file: {doc.filename}\n{doc.extracted_text}"
            texts_to_embed.append((i, text))

    # Batch encode uncached docs
    if texts_to_embed:
        indices, texts = zip(*texts_to_embed)
        embeddings = model.encode(
            list(texts),
            batch_size=32,
            show_progress_bar=False,
            normalize_embeddings=True,
        ).tolist()

        for i, (doc_idx, _) in enumerate(texts_to_embed):
            docs[doc_idx].embedding = embeddings[i]
            cache_key = docs[doc_idx].file_hash
            if cache_key:
                _cache[cache_key] = embeddings[i]

            if progress_callback:
                progress_callback(i + 1, len(texts_to_embed))

        _save_cache()

    return docs


def get_embeddings_matrix(docs: list[FileDocument]):
    """
    Return a numpy array of shape (N, D) from docs that have embeddings.
    Docs without embeddings get a zero vector.
    """
    import numpy as np

    dim = None
    for doc in docs:
        if doc.embedding:
            dim = len(doc.embedding)
            break
    if dim is None:
        raise ValueError("No embeddings found — run embed_documents first.")

    matrix = np.zeros((len(docs), dim), dtype="float32")
    for i, doc in enumerate(docs):
        if doc.embedding:
            matrix[i] = doc.embedding
    return matrix
