"""Embedding entry point. Default: deterministic hashing embedder. FEATURE_AZURE_OPENAI_EMBEDDINGS: Azure OpenAI."""
from __future__ import annotations

from app.embeddings.hashing import DIM
from app.embeddings.hashing import embed as _hash_embed


def embed(text: str, dim: int = DIM) -> list[float]:
    from app.core.features import get_features

    if get_features().azure_openai_embeddings:
        from app.embeddings.azure_openai import get_azure_embedder

        return get_azure_embedder().embed(text, dim)
    return _hash_embed(text, dim)


__all__ = ["DIM", "embed"]
