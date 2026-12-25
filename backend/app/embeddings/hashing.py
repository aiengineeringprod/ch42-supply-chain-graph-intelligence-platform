"""Deterministic local embedder (default). Token + character-trigram feature hashing, L2-normalised.

It is NOT a semantic model; it gives stable, reproducible vectors so tests and the demo need no API key.
"""
from __future__ import annotations

import hashlib
import math
import re

DIM = 64
_TOKEN = re.compile(r"[a-z0-9]+")


def _bucket(feature: str, dim: int) -> tuple[int, float]:
    digest = hashlib.sha256(feature.encode("utf-8")).digest()
    idx = int.from_bytes(digest[:4], "big") % dim
    sign = 1.0 if digest[4] & 1 else -1.0
    return idx, sign


def embed(text: str, dim: int = DIM) -> list[float]:
    norm = " ".join(text.lower().split())
    vec = [0.0] * dim
    for tok in _TOKEN.findall(norm):
        idx, sign = _bucket(f"tok:{tok}", dim)
        vec[idx] += 2.0 * sign
    padded = f"  {norm}  "
    for i in range(len(padded) - 2):
        idx, sign = _bucket(f"tri:{padded[i:i + 3]}", dim)
        vec[idx] += sign
    norm2 = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [round(v / norm2, 6) for v in vec]
