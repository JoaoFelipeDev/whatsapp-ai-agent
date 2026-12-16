"""Busca vetorial com embeddings falsos determinísticos — sem API."""

from __future__ import annotations

import hashlib
import math
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from whatsapp_agent.rag import answer_from_keyword, load_sections, search
from whatsapp_agent.vector_rag import (
    answer_from_hits,
    build_or_load_index,
    chunk_knowledge_base,
    cosine_similarity,
    vector_search,
)

ROOT = Path(__file__).resolve().parents[1]
KB = ROOT / "data" / "knowledge-base.md"


class FakeEmbedder:
    """Bag-of-chars → vetor fixo; textos parecidos ficam próximos."""

    dim = 64

    def _vec(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        tokens = re_tokens(text)
        for token in tokens:
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            idx = digest[0] % self.dim
            vec[idx] += 1.0 + (digest[1] / 255.0)
        # L2 normalize
        norm = math.sqrt(sum(x * x for x in vec)) or 1.0
        return [x / norm for x in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)


def re_tokens(text: str) -> list[str]:
    import re
    import unicodedata

    norm = unicodedata.normalize("NFKD", text.lower())
    flat = "".join(c for c in norm if not unicodedata.combining(c))
    return re.findall(r"[a-z0-9]{3,}", flat)


class VectorRagUnitTest(unittest.TestCase):
    def test_cosine_identical(self):
        v = [1.0, 0.0, 0.0]
        self.assertAlmostEqual(cosine_similarity(v, v), 1.0)

    def test_chunking_keeps_section_titles(self):
        chunks = chunk_knowledge_base(KB, split_faq=True)
        self.assertTrue(chunks)
        self.assertTrue(all(c.get("title") for c in chunks))
        faq_chunks = [c for c in chunks if "frequentes" in c["title"].lower()]
        self.assertGreaterEqual(len(faq_chunks), 3)

    def test_vector_search_with_fake_embeddings(self):
        embedder = FakeEmbedder()
        with tempfile.TemporaryDirectory() as tmp:
            # build_or_load_index writes to project .cache; call pieces directly
            chunks = chunk_knowledge_base(KB, split_faq=True)
            texts = [f"{c['title']}\n{c['text']}" for c in chunks]
            index = {
                "chunks": chunks,
                "vectors": embedder.embed_documents(texts),
                "embedding_model": "fake",
                "split_faq": True,
            }
            hits = vector_search(
                "Quanto custa o combo corte e barba?",
                index,
                embedder,
                top_k=3,
                min_score=0.01,
            )
            self.assertTrue(hits)
            self.assertIn("Serviços", hits[0]["title"])
            answered = answer_from_hits("combo", hits)
            self.assertIn("[fonte:", answered["answer"])
            self.assertFalse(answered["abstained"])

    def test_below_threshold_abstains(self):
        answered = answer_from_hits("x", [])
        self.assertTrue(answered["abstained"])
        self.assertIn("transferir", answered["answer"].lower())

    def test_keyword_baseline_still_works(self):
        sections = load_sections(KB)
        hits = search("combo corte e barba", sections, top_k=1)
        self.assertTrue(hits)
        result = answer_from_keyword("combo", sections)
        self.assertIn("[fonte:", result["answer"])

    def test_cache_reuses_when_hash_matches(self):
        embedder = FakeEmbedder()
        # Usa o caminho real de cache do projeto, mas com force=False após 1 build.
        # Isola redirecionando via monkeypatch do cache_path.
        import whatsapp_agent.vector_rag as vr

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)

            def _cache(kb_path: Path) -> Path:
                return tmp_path / f"kb_vectors_{kb_path.stem}.json"

            original = vr.cache_path
            vr.cache_path = _cache  # type: ignore[assignment]
            try:
                first = build_or_load_index(KB, embedder, force=True)
                second = build_or_load_index(KB, embedder, force=False)
                self.assertEqual(first["kb_sha256"], second["kb_sha256"])
                self.assertEqual(len(first["chunks"]), len(second["chunks"]))
            finally:
                vr.cache_path = original  # type: ignore[assignment]


if __name__ == "__main__":
    unittest.main()
