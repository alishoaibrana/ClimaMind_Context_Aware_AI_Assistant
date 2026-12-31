"""
embeddings.py — text embeddings from the Gemini API.
"""
from __future__ import annotations

import math
from functools import lru_cache

import httpx
from google import genai
from google.genai import errors, types

from config import GEMINI_API_KEY

EMBEDDING_MODEL = "gemini-embedding-001"
EMBEDDING_DIMENSIONS = 768
MAX_BATCH_SIZE = 100  # Gemini's limit of texts per batch request


class EmbeddingError(RuntimeError):
    """The Gemini API could not produce embeddings."""


@lru_cache(maxsize=1)
def get_client() -> genai.Client:
    if not GEMINI_API_KEY:
        raise EmbeddingError("GEMINI_API_KEY is not configured in environment or .env")
    return genai.Client(
        api_key=GEMINI_API_KEY,
        http_options=types.HttpOptions(
            timeout=30_000,  # milliseconds
            # Retries rate limits (429) and temporary server errors.
            retry_options=types.HttpRetryOptions(attempts=4, initial_delay=2, max_delay=20),
        ),
    )


def _embed(texts: list[str], task_type: str) -> list[list[float]]:
    client = get_client()
    config = types.EmbedContentConfig(
        task_type=task_type, output_dimensionality=EMBEDDING_DIMENSIONS
    )
    vectors: list[list[float]] = []
    for start in range(0, len(texts), MAX_BATCH_SIZE):
        batch = texts[start : start + MAX_BATCH_SIZE]
        try:
            result = client.models.embed_content(
                model=EMBEDDING_MODEL, contents=batch, config=config
            )
        except (errors.APIError, httpx.HTTPError) as error:
            raise EmbeddingError(f"Gemini embedding request failed: {error}") from error
        vectors.extend(_normalize(item.values) for item in result.embeddings)
    return vectors


def _normalize(vector: list[float]) -> list[float]:
    """Gemini only returns unit-length vectors at the full 3072 dimensions."""
    norm = math.sqrt(sum(value * value for value in vector))
    return [value / norm for value in vector] if norm else vector


def embed_documents(texts: list[str]) -> list[list[float]]:
    return _embed(texts, "RETRIEVAL_DOCUMENT")


def embed_query(text: str) -> list[float]:
    return _embed([text], "RETRIEVAL_QUERY")[0]
