"""Knowledge-base retrieval.

Phase 2 of the checklist replaces this keyword baseline with embeddings +
a vector store (LlamaIndex/Pinecone). Keeping the naive version first is
deliberate: it is the baseline the real RAG has to beat on the evaluation
questions in docs/evaluation-questions.md.
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(char for char in text if not unicodedata.combining(char))


def load_sections(path: str | Path) -> list[dict]:
    raw = Path(path).read_text(encoding="utf-8")
    sections = []
    for chunk in re.split(r"^## ", raw, flags=re.MULTILINE)[1:]:
        title, _, body = chunk.partition("\n")
        sections.append({"title": title.strip(), "text": body.strip()})
    return sections


def search(query: str, sections: list[dict], top_k: int = 2) -> list[dict]:
    """Naive keyword overlap. Returns sections with a score, best first."""
    terms = {term for term in re.findall(r"[a-z0-9]+", _normalize(query)) if len(term) > 2}
    scored = []
    for section in sections:
        haystack = _normalize(section["title"] + " " + section["text"])
        score = sum(haystack.count(term) for term in terms)
        if score:
            scored.append({**section, "score": score})
    return sorted(scored, key=lambda item: item["score"], reverse=True)[:top_k]
