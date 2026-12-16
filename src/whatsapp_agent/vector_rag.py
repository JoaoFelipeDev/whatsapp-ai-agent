"""RAG vetorial local (Fase 2): chunks por seção, embeddings em cache, cosine search.

Sem Pinecone. Reindexa só se o hash da knowledge base mudar.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
from pathlib import Path
from typing import Any, Protocol

from dotenv import load_dotenv

from .rag import load_sections

DEFAULT_EMBEDDING_MODEL = "gemini-embedding-001"
DEFAULT_TOP_K = 3
DEFAULT_MIN_SCORE = 0.45
# Ajuste Fase 2: FAQ + políticas em subchunks (atraso, sinal, o que nunca fazer).
SPLIT_FAQ = True
CHUNK_VERSION = 2
_SPLIT_TITLES = (
    "perguntas frequentes",
    "agendamento",
    "o que o agente nunca deve fazer",
)


class Embedder(Protocol):
    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def cache_path(kb_path: Path) -> Path:
    return _project_root() / ".cache" / f"kb_vectors_{kb_path.stem}.json"


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def _split_section_parts(title: str, text: str) -> list[str]:
    """Quebra FAQ por pergunta (**…**) e políticas por bullets (- …)."""
    lower = title.lower()
    if lower.startswith("perguntas frequentes"):
        parts = re.split(r"\n(?=\*\*)", text)
        return [p.strip() for p in parts if p.strip()]
    if any(lower.startswith(name) for name in _SPLIT_TITLES[1:]):
        parts = re.split(r"\n(?=- )", text)
        return [p.strip() for p in parts if p.strip()]
    return [text]


def chunk_knowledge_base(path: str | Path, *, split_faq: bool = SPLIT_FAQ) -> list[dict]:
    """Um chunk por seção ##; FAQ/políticas opcionalmente em subchunks."""
    sections = load_sections(path)
    chunks: list[dict] = []
    for section in sections:
        title = section["title"]
        text = section["text"].strip()
        should_split = split_faq and any(
            title.lower().startswith(name) for name in _SPLIT_TITLES
        )
        parts = _split_section_parts(title, text) if should_split else [text]
        for part in parts:
            chunks.append(
                {
                    "title": title,
                    "text": part,
                    "id": f"{title}::{len(chunks)}",
                }
            )
    return chunks


def make_google_embedder(api_key: str | None = None, model: str | None = None) -> Embedder:
    load_dotenv()
    key = (api_key or os.getenv("GOOGLE_API_KEY") or "").strip()
    if not key:
        raise RuntimeError("GOOGLE_API_KEY necessária para indexar embeddings")
    model_name = (model or os.getenv("EMBEDDING_MODEL") or DEFAULT_EMBEDDING_MODEL).strip()
    from langchain_google_genai import GoogleGenerativeAIEmbeddings

    return GoogleGenerativeAIEmbeddings(model=model_name, google_api_key=key)


def _load_cache(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _save_cache(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def build_or_load_index(
    kb_path: str | Path,
    embedder: Embedder,
    *,
    force: bool = False,
    split_faq: bool = SPLIT_FAQ,
) -> dict[str, Any]:
    """Carrega cache se o hash da base bater; senão indexa uma vez."""
    kb = Path(kb_path)
    cache = cache_path(kb)
    digest = file_sha256(kb)
    model_name = getattr(embedder, "model", None) or os.getenv(
        "EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL
    )
    if not force:
        cached = _load_cache(cache)
        if (
            cached
            and cached.get("kb_sha256") == digest
            and cached.get("split_faq") == split_faq
            and cached.get("chunk_version") == CHUNK_VERSION
            and cached.get("embedding_model") == model_name
            and cached.get("chunks")
            and cached.get("vectors")
        ):
            return cached

    chunks = chunk_knowledge_base(kb, split_faq=split_faq)
    texts = [f"{c['title']}\n{c['text']}" for c in chunks]
    vectors = embedder.embed_documents(texts)
    payload = {
        "kb_sha256": digest,
        "kb_path": str(kb),
        "embedding_model": model_name,
        "split_faq": split_faq,
        "chunk_version": CHUNK_VERSION,
        "chunks": chunks,
        "vectors": vectors,
    }
    _save_cache(cache, payload)
    return payload


def vector_search(
    query: str,
    index: dict[str, Any],
    embedder: Embedder,
    *,
    top_k: int = DEFAULT_TOP_K,
    min_score: float = DEFAULT_MIN_SCORE,
) -> list[dict]:
    """Busca por similaridade de cosseno; descarta hits abaixo do limiar."""
    query_vec = embedder.embed_query(query)
    scored: list[dict] = []
    for chunk, vector in zip(index["chunks"], index["vectors"]):
        score = cosine_similarity(query_vec, vector)
        if score >= min_score:
            scored.append(
                {
                    "title": chunk["title"],
                    "text": chunk["text"],
                    "id": chunk.get("id"),
                    "score": round(score, 4),
                }
            )
    scored.sort(key=lambda item: item["score"], reverse=True)
    return scored[: max(1, int(top_k))]


def answer_from_hits(query: str, hits: list[dict]) -> dict[str, Any]:
    """Resposta só com o contexto recuperado + citação. Sem invenção."""
    if not hits:
        return {
            "answer": (
                "Não encontrei isso com segurança na base da barbearia. "
                "Posso transferir você para a equipe, se quiser."
            ),
            "sources": [],
            "abstained": True,
        }
    top = hits[0]
    body = top["text"].strip()
    # Mantém trecho legível no WhatsApp.
    if len(body) > 700:
        body = body[:700].rstrip() + "…"
    answer = f"{body}\n\n[fonte: {top['title']}]"
    return {"answer": answer, "sources": hits, "abstained": False}
