"""Document ingestion pipeline: load -> chunk -> embed -> pgvector.

LangChain provides Document objects and the RecursiveCharacterTextSplitter. Embeddings are deterministic by default.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.embeddings import embed

DOCS_DIR = Path(__file__).resolve().parents[2] / "fixtures" / "documents"


@dataclass(frozen=True)
class Loaded:
    title: str
    ref: str
    content_hash: str
    documents: list[Document]


def load_text_files(directory: Path = DOCS_DIR) -> list[Loaded]:
    """Only .txt files from the allowlisted fixture folder; size-capped; content hashed for lineage."""
    loaded: list[Loaded] = []
    for path in sorted(directory.glob("*.txt")):
        raw = path.read_bytes()
        if len(raw) > 64 * 1024:
            raise ValueError(f"{path.name} exceeds 64 KiB ingestion limit")
        text = raw.decode("utf-8", errors="strict")
        digest = hashlib.sha256(raw).hexdigest()
        doc = Document(page_content=text, metadata={"source": path.name, "sha256": digest})
        loaded.append(Loaded(title=path.stem.replace("_", " "), ref=f"fixture://documents/{path.name}",
                             content_hash=digest, documents=[doc]))
    return loaded


def chunk(loaded: list[Loaded], chunk_size: int = 300, overlap: int = 40) -> list[tuple[Loaded, list[str]]]:
    splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=overlap)
    out = []
    for item in loaded:
        out.append((item, [c.page_content for c in splitter.split_documents(item.documents)]))
    return out


def embed_chunks(chunked) -> list[tuple[Loaded, list[tuple[int, str, list[float]]]]]:
    return [(item, [(i, text, embed(text)) for i, text in enumerate(texts)]) for item, texts in chunked]
