"""
vector_store.py — document chunks and similarity search in PostgreSQL (pgvector).

Uploaded files belong to one session and its user. The default knowledge base is
shared by everyone, so its chunks have neither a session_id nor a user_id.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

import embeddings
from models import DocumentChunk

TOP_K = 4
_KNOWLEDGE_BASE_LOCK = 7_261_001  # arbitrary id for the PostgreSQL advisory lock


def split_documents(documents: list[Document]) -> list[Document]:
    for document in documents:
        # PostgreSQL text columns reject NUL, which some PDFs contain.
        document.page_content = document.page_content.replace("\x00", "")
    splitter = RecursiveCharacterTextSplitter(chunk_size=500, chunk_overlap=50)
    return splitter.split_documents(documents)


def _owned_by(session_id: str | None, user_id: int | None):
    """Match one owner exactly; None matches only NULL."""
    return (
        DocumentChunk.session_id.is_not_distinct_from(session_id),
        DocumentChunk.user_id.is_not_distinct_from(user_id),
    )


def replace_chunks(
    db: Session,
    chunks: list[Document],
    vectors: list[list[float]],
    *,
    session_id: str | None,
    user_id: int | None,
    content_hash: str | None = None,
) -> None:
    """Swap the session's chunks for new ones. The caller commits."""
    db.execute(delete(DocumentChunk).where(DocumentChunk.session_id.is_not_distinct_from(session_id)))
    db.add_all(
        DocumentChunk(
            session_id=session_id,
            user_id=user_id,
            source=chunk.metadata.get("source"),
            content=chunk.page_content,
            content_hash=content_hash,
            embedding=vector,
        )
        for chunk, vector in zip(chunks, vectors, strict=True)
    )


def count_chunks(db: Session, *, session_id: str | None, user_id: int | None) -> int:
    return db.scalar(
        select(func.count()).select_from(DocumentChunk).where(*_owned_by(session_id, user_id))
    )


def search(
    db: Session, query: str, *, session_id: str | None, user_id: int | None
) -> list[Document]:
    """Return the chunks closest to the query by cosine distance."""
    vector = embeddings.embed_query(query)
    chunks = db.scalars(
        select(DocumentChunk)
        .where(*_owned_by(session_id, user_id))
        .order_by(DocumentChunk.embedding.cosine_distance(vector))
        .limit(TOP_K)
    )
    return [
        Document(page_content=chunk.content, metadata={"source": chunk.source}) for chunk in chunks
    ]


def ensure_knowledge_base(db: Session, path: Path) -> None:
    """Index the default knowledge base if it is missing or its file has changed."""
    content = path.read_text(encoding="utf-8")
    content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
    # Held until commit/rollback, so two workers starting together index it once.
    db.execute(text("SELECT pg_advisory_xact_lock(:id)"), {"id": _KNOWLEDGE_BASE_LOCK})
    indexed_hash = db.scalar(
        select(DocumentChunk.content_hash).where(DocumentChunk.session_id.is_(None)).limit(1)
    )
    if indexed_hash != content_hash:
        chunks = split_documents([Document(page_content=content, metadata={"source": path.name})])
        vectors = embeddings.embed_documents([chunk.page_content for chunk in chunks])
        replace_chunks(
            db, chunks, vectors, session_id=None, user_id=None, content_hash=content_hash
        )
    db.commit()
