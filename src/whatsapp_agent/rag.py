"""Knowledge-base retrieval.

Keyword baseline (Fase 1) permanece para comparação.
RAG vetorial (Fase 2) vive em vector_rag.py e é o padrão via RAG_MODE=vector.
"""

from __future__ import annotations

import os
import re
import unicodedata
from pathlib import Path
from typing import Any

from dotenv import load_dotenv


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
            scored.append({**section, "score": float(score)})
    return sorted(scored, key=lambda item: item["score"], reverse=True)[:top_k]


def answer_from_keyword(query: str, sections: list[dict], top_k: int = 2) -> dict[str, Any]:
    hits = search(query, sections, top_k=top_k)
    if not hits:
        return {
            "answer": (
                "Não encontrei essa informação na base da barbearia. "
                "Posso transferir você para a equipe, se quiser."
            ),
            "sources": [],
            "abstained": True,
            "mode": "keyword",
        }
    top = hits[0]
    body = top["text"].strip().split("\n\n")[0].strip()
    if len(body) > 500:
        body = body[:500].rstrip() + "…"
    return {
        "answer": f"{body}\n\n[fonte: {top['title']}]",
        "sources": hits,
        "abstained": False,
        "mode": "keyword",
    }


def _rag_settings() -> tuple[str, int, float]:
    load_dotenv()
    mode = (os.getenv("RAG_MODE") or "vector").strip().lower()
    top_k = int(os.getenv("RAG_TOP_K") or "3")
    min_score = float(os.getenv("RAG_MIN_SCORE") or "0.45")
    return mode, top_k, min_score


def answer_question(
    query: str,
    knowledge_base: str | Path,
    *,
    mode: str | None = None,
    embedder: Any | None = None,
    index: dict[str, Any] | None = None,
    top_k: int | None = None,
    min_score: float | None = None,
) -> dict[str, Any]:
    """Responde só com trechos recuperados. mode=keyword|vector."""
    cfg_mode, cfg_k, cfg_min = _rag_settings()
    use_mode = (mode or cfg_mode).lower()
    k = cfg_k if top_k is None else top_k
    threshold = cfg_min if min_score is None else min_score
    kb = Path(knowledge_base)

    if use_mode == "keyword":
        sections = load_sections(kb)
        result = answer_from_keyword(query, sections, top_k=k)
        return result

    from .vector_rag import (
        answer_from_hits,
        build_or_load_index,
        make_google_embedder,
        vector_search,
    )

    active_embedder = embedder or make_google_embedder()
    active_index = index or build_or_load_index(kb, active_embedder)
    hits = vector_search(
        query, active_index, active_embedder, top_k=k, min_score=threshold
    )
    result = answer_from_hits(query, hits)
    result["mode"] = "vector"
    return result
