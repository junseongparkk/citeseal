"""Candidate answer generators.

``ReplayGenerator`` serves candidate answers recorded in ``data/demo_questions.json``
(labelled ``source: "replay"`` everywhere it is used; no network, fully deterministic).

``OpenAIGenerator`` is the live path: it asks an OpenAI chat model to answer from the
retrieved passages and to end every sentence with a ``[passage_id]`` citation marker.
It requires ``OPENAI_API_KEY`` and the ``openai`` package.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Optional

from .textutil import normalize_text

REPLAY_SOURCE = "replay"
OPENAI_SOURCE = "openai"

ANSWER_INSTRUCTIONS = (
    "You are a careful research assistant. Answer the question using ONLY the numbered "
    "passages below. Write short declarative sentences. End every sentence with the id of "
    "the passage it relies on in square brackets, for example [doc-id#p1#c2]. If a passage "
    "does not support a statement, do not make that statement."
)


class GeneratorError(RuntimeError):
    pass


class ReplayGenerator:
    """Deterministic candidate answers loaded from a JSON file."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        self.questions: list[dict[str, Any]] = payload.get("questions", [])
        self._by_id = {q["q_id"]: q for q in self.questions}
        self._by_text = {normalize_text(q["question"]).lower(): q for q in self.questions}

    def list_questions(self) -> list[dict[str, str]]:
        return [{"q_id": q["q_id"], "question": q["question"]} for q in self.questions]

    def lookup(self, question: Optional[str] = None, q_id: Optional[str] = None) -> dict[str, Any]:
        if q_id and q_id in self._by_id:
            return self._by_id[q_id]
        if question:
            key = normalize_text(question).lower()
            if key in self._by_text:
                return self._by_text[key]
        raise GeneratorError(
            "no replay candidate found for this question; pass --qid from `python -m citeseal list` "
            "or run with a live generator (OPENAI_API_KEY)"
        )

    def generate(
        self,
        question: str,
        q_id: Optional[str] = None,
        retrieved: Optional[list] = None,
    ) -> dict[str, Any]:
        item = self.lookup(question=question, q_id=q_id)
        return {
            "candidate": item["candidate_answer"],
            "source": REPLAY_SOURCE,
            "q_id": item["q_id"],
            "model": None,
        }


class OpenAIGenerator:
    """Live candidate generator over the retrieved passages."""

    def __init__(self, model: Optional[str] = None, temperature: float = 0.0):
        self.model = model or os.environ.get("OPENAI_MODEL") or "gpt-4.1-mini"
        self.temperature = temperature

    @staticmethod
    def build_messages(question: str, retrieved: list) -> list[dict[str, str]]:
        lines = []
        for passage, _score in retrieved:
            lines.append(f"[{passage.passage_id}] {passage.text}")
        context = "\n".join(lines) if lines else "(no passages retrieved)"
        user = f"Question: {question}\n\nPassages:\n{context}"
        return [
            {"role": "system", "content": ANSWER_INSTRUCTIONS},
            {"role": "user", "content": user},
        ]

    def generate(
        self,
        question: str,
        q_id: Optional[str] = None,
        retrieved: Optional[list] = None,
    ) -> dict[str, Any]:
        try:
            from openai import OpenAI  # type: ignore
        except Exception as exc:  # pragma: no cover - depends on optional package
            raise GeneratorError("the openai package is required for the live generator") from exc
        if not os.environ.get("OPENAI_API_KEY"):
            raise GeneratorError("OPENAI_API_KEY is not set")
        retrieved = retrieved or []
        client = OpenAI()
        response = client.chat.completions.create(
            model=self.model,
            temperature=self.temperature,
            messages=self.build_messages(question, retrieved),
        )
        text = (response.choices[0].message.content or "").strip()
        return {"candidate": text, "source": OPENAI_SOURCE, "q_id": q_id, "model": self.model}
