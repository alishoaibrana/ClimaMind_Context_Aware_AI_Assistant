from __future__ import annotations

from sqlalchemy import select, text

import embeddings
import main
from database import SessionLocal
from models import DocumentChunk

PENGUINS = b"Emperor penguins on Torgersen island eat krill."


def upload(client, content=PENGUINS, headers=None, session_id=None, name="penguins.txt"):
    return client.post(
        "/upload",
        files={"file": (name, content)},
        data={"session_id": session_id} if session_id else {},
        headers=headers or {},
    )


def ask(client, session_id, message="What do penguins eat?", headers=None):
    return client.post(
        "/chat", json={"session_id": session_id, "message": message}, headers=headers or {}
    )


def chunks_of(session_id):
    with SessionLocal() as db:
        return list(db.scalars(select(DocumentChunk).where(DocumentChunk.session_id == session_id)))


def delete_chunks(session_id):
    with SessionLocal() as db:
        db.execute(text("DELETE FROM document_chunks WHERE session_id = :s"), {"s": session_id})
        db.commit()


def test_upload_stores_chunks_with_user_and_session(client, login):
    alice = login("alice")
    user_id = client.get("/auth/me", headers=alice).json()["id"]

    response = upload(client, headers=alice)

    assert response.status_code == 200, response.text
    chunks = chunks_of(response.json()["session_id"])
    assert len(chunks) == response.json()["chunks_created"] == 1
    assert chunks[0].user_id == user_id
    assert len(chunks[0].embedding) == 768


def test_answer_uses_uploaded_file(client):
    session_id = upload(client).json()["session_id"]

    response = ask(client, session_id)

    assert response.status_code == 200, response.text
    assert "Torgersen island" in response.json()["answer"]


def test_follow_up_question_still_uses_uploaded_file(client):
    session_id = upload(client).json()["session_id"]
    ask(client, session_id)

    answer = ask(client, session_id, "Where do the penguins live?").json()["answer"]

    assert "Context:\nEmperor penguins on Torgersen island" in answer


def test_other_sessions_chunks_are_never_retrieved(client):
    session_id = upload(client).json()["session_id"]
    upload(client, b"Penguins eat pizza in the other session.")

    answer = ask(client, session_id).json()["answer"]

    assert "krill" in answer
    assert "pizza" not in answer


def test_chunks_of_another_user_in_the_session_are_ignored(client, login):
    alice, bob = login("alice"), login("bob")
    session_id = upload(client, headers=alice).json()["session_id"]
    bob_id = client.get("/auth/me", headers=bob).json()["id"]
    with SessionLocal() as db:
        db.execute(
            text("UPDATE document_chunks SET user_id = :u WHERE session_id = :s"),
            {"u": bob_id, "s": session_id},
        )
        db.commit()

    assert ask(client, session_id, headers=alice).status_code == 409


def test_other_user_cannot_chat_or_upload_into_a_session(client, login):
    alice, bob = login("alice"), login("bob")
    session_id = upload(client, headers=alice).json()["session_id"]

    assert ask(client, session_id, headers=bob).status_code == 403
    assert upload(client, b"overwritten", headers=bob, session_id=session_id).status_code == 403
    assert "krill" in chunks_of(session_id)[0].content


def test_missing_chunks_ask_for_reupload_instead_of_using_knowledge_base(client):
    session_id = upload(client).json()["session_id"]
    delete_chunks(session_id)

    response = ask(client, session_id)

    assert response.status_code == 409
    assert "penguins.txt" in response.json()["detail"]
    assert "upload" in response.json()["detail"].lower()
    assert client.get(f"/sessions/{session_id}/messages").json() == []


def test_reupload_repairs_a_session_with_missing_chunks(client):
    session_id = upload(client).json()["session_id"]
    delete_chunks(session_id)

    assert upload(client, session_id=session_id).status_code == 200
    assert "krill" in ask(client, session_id).json()["answer"]


def test_new_upload_replaces_the_sessions_previous_file(client):
    session_id = upload(client).json()["session_id"]

    upload(client, b"Penguins eat sardines.", session_id=session_id, name="new.txt")

    assert [chunk.content for chunk in chunks_of(session_id)] == ["Penguins eat sardines."]


def test_failed_embedding_keeps_the_previous_file(client, monkeypatch):
    session_id = upload(client).json()["session_id"]

    def fail(texts):
        raise embeddings.EmbeddingError("quota exceeded")

    monkeypatch.setattr(embeddings, "embed_documents", fail)
    response = upload(client, b"new content", session_id=session_id, name="new.txt")

    assert response.status_code == 502
    assert "quota exceeded" in response.json()["detail"]
    assert "krill" in chunks_of(session_id)[0].content
    [session] = client.get("/sessions").json()
    assert session["filename"] == "penguins.txt"


def test_nul_characters_from_pdf_text_are_removed(client):
    response = upload(client, b"krill\x00 is food")

    assert response.status_code == 200, response.text
    assert chunks_of(response.json()["session_id"])[0].content == "krill is food"


def test_deleting_a_session_deletes_its_chunks(client):
    session_id = upload(client).json()["session_id"]

    client.delete(f"/sessions/{session_id}")

    assert chunks_of(session_id) == []


def test_session_without_a_file_uses_the_knowledge_base(client):
    session = client.post("/sessions", json={}).json()

    response = ask(client, session["session_id"], "What causes global warming?")

    assert session["chunks_created"] > 0
    assert response.status_code == 200, response.text
    assert "global warming" in response.json()["answer"].split("Context:")[1].lower()


def test_knowledge_base_is_embedded_only_when_it_changes(client, monkeypatch, tmp_path):
    calls = []
    original = embeddings.embed_documents
    monkeypatch.setattr(
        embeddings, "embed_documents", lambda texts: calls.append(texts) or original(texts)
    )
    main.on_startup()
    assert calls == []

    changed = tmp_path / "knowledge_base.txt"
    changed.write_text("Volcanoes also emit carbon.", encoding="utf-8")
    monkeypatch.setattr(main, "DEFAULT_KB_PATH", changed)
    main.on_startup()

    assert calls == [["Volcanoes also emit carbon."]]
    assert [chunk.content for chunk in chunks_of(None)] == ["Volcanoes also emit carbon."]


def test_startup_survives_an_embedding_outage(client, monkeypatch):
    def fail(texts):
        raise embeddings.EmbeddingError("Gemini is down")

    with SessionLocal() as db:
        db.execute(text("DELETE FROM document_chunks"))
        db.commit()
    monkeypatch.setattr(embeddings, "embed_documents", fail)
    main.on_startup()

    session_id = client.post("/sessions", json={}).json()["session_id"]
    response = ask(client, session_id)
    assert response.status_code == 502
    assert "Gemini is down" in response.json()["detail"]
