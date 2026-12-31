"""
Shared pytest fixtures.

Tests write to a real PostgreSQL + pgvector database, so they only ever run
against TEST_DATABASE_URL and never against the DATABASE_URL in backend/.env.
"""
from __future__ import annotations

import hashlib
import math
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")
if not TEST_DATABASE_URL:
    pytest.exit("Set TEST_DATABASE_URL to a throwaway pgvector database to run the tests.", 2)

# Set before the app is imported: load_dotenv() does not override existing values.
os.environ["DATABASE_URL"] = TEST_DATABASE_URL


def fake_vector(text: str) -> list[float]:
    """Deterministic bag-of-words vector: texts sharing words are close in cosine distance."""
    vector = [0.0] * 768
    for word in text.lower().split():
        word = word.strip(".,?!:;()")
        vector[int(hashlib.md5(word.encode()).hexdigest(), 16) % 768] += 1.0
    norm = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / norm for value in vector]


@pytest.fixture
def client(monkeypatch):
    """API client on an empty database, with only the Gemini and Groq calls replaced."""
    from fastapi.testclient import TestClient
    from langchain_core.messages import AIMessage
    from langchain_core.runnables import RunnableLambda

    import embeddings
    import main
    from database import Base, engine

    monkeypatch.setattr(
        embeddings, "embed_documents", lambda texts: [fake_vector(text) for text in texts]
    )
    monkeypatch.setattr(embeddings, "embed_query", fake_vector)
    # Echoing the prompt back makes the retrieved context visible in the answer.
    monkeypatch.setattr(
        main,
        "get_llm",
        lambda: RunnableLambda(lambda prompt: AIMessage(content=prompt.to_string())),
    )

    Base.metadata.drop_all(bind=engine)
    main.chat_histories.clear()
    with TestClient(main.app) as test_client:
        yield test_client


@pytest.fixture
def login(client):
    """Create a user and return the Authorization header for them."""
    from auth import create_access_token
    from database import SessionLocal
    from models import User

    def _login(name: str) -> dict[str, str]:
        with SessionLocal() as db:
            user = User(google_id=name, email=f"{name}@example.com", name=name)
            db.add(user)
            db.commit()
            token = create_access_token({"sub": str(user.id)})
        return {"Authorization": f"Bearer {token}"}

    return _login
