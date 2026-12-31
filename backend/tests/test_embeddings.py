from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

import embeddings


class RecordingClient:
    """Stands in for genai.Client and returns un-normalised vectors, as Gemini does at 768 dims."""

    def __init__(self):
        self.calls = []
        self.models = self

    def embed_content(self, *, model, contents, config):
        self.calls.append(SimpleNamespace(model=model, contents=contents, config=config))
        return SimpleNamespace(
            embeddings=[SimpleNamespace(values=[float(len(text))] * 768) for text in contents]
        )


@pytest.fixture
def gemini(monkeypatch):
    client = RecordingClient()
    monkeypatch.setattr(embeddings, "get_client", lambda: client)
    return client


def test_document_vectors_are_768_dim_and_unit_length(gemini):
    [vector] = embeddings.embed_documents(["some text"])

    assert len(vector) == 768
    assert math.isclose(math.sqrt(sum(v * v for v in vector)), 1.0, rel_tol=1e-9)


def test_documents_and_queries_use_their_own_task_type(gemini):
    embeddings.embed_documents(["doc"])
    embeddings.embed_query("question")

    assert [call.config.task_type for call in gemini.calls] == ["RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY"]
    assert {call.model for call in gemini.calls} == {"gemini-embedding-001"}
    assert {call.config.output_dimensionality for call in gemini.calls} == {768}


def test_large_documents_are_sent_in_batches_of_100(gemini):
    vectors = embeddings.embed_documents(["x"] * 250)

    assert len(vectors) == 250
    assert [len(call.contents) for call in gemini.calls] == [100, 100, 50]


def test_missing_api_key_is_reported(monkeypatch):
    monkeypatch.setattr(embeddings, "GEMINI_API_KEY", None)
    embeddings.get_client.cache_clear()

    with pytest.raises(embeddings.EmbeddingError, match="GEMINI_API_KEY"):
        embeddings.embed_query("question")
