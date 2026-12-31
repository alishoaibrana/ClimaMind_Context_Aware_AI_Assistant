from __future__ import annotations

import pytest
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

import main


@pytest.fixture
def models(monkeypatch):
    """Replace both chat model classes; `calls` records which ones were asked."""
    calls = []
    failing = set()

    def fake(name):
        def answer(_prompt):
            calls.append(name)
            if name in failing:
                raise RuntimeError(f"{name} rate limit reached")
            return AIMessage(content=f"answer from {name}")

        return lambda **_settings: RunnableLambda(answer)

    monkeypatch.setattr(main, "llm", None)
    monkeypatch.setattr(main, "GROQ_API_KEY", "test")
    monkeypatch.setattr(main, "GEMINI_API_KEY", "test")
    monkeypatch.setattr(main, "ChatGroq", fake("groq"))
    monkeypatch.setattr(main, "ChatGoogleGenerativeAI", fake("gemini"))
    return calls, failing


def test_groq_answers_and_gemini_is_not_called(models):
    calls, _ = models

    assert main.get_llm().invoke("question").content == "answer from groq"
    assert calls == ["groq"]


def test_gemini_answers_when_groq_fails(models, caplog):
    calls, failing = models
    failing.add("groq")

    assert main.get_llm().invoke("question").content == "answer from gemini"
    assert calls == ["groq", "gemini"]
    assert "Gemini" in caplog.text


def test_error_is_raised_when_both_fail(models):
    _, failing = models
    failing.update({"groq", "gemini"})

    with pytest.raises(RuntimeError, match="rate limit reached"):
        main.get_llm().invoke("question")
