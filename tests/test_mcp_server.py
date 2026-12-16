"""Ferramentas MCP — sem API externa (embeddings falsos)."""

from __future__ import annotations

import asyncio
import hashlib
import json
import math
import re
import sys
import unicodedata
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from whatsapp_agent.booking import BookingStore
from whatsapp_agent.mcp_server import create_mcp_server
from whatsapp_agent.vector_rag import chunk_knowledge_base

ROOT = Path(__file__).resolve().parents[1]
KB = ROOT / "data" / "knowledge-base.md"


class FakeEmbedder:
    dim = 64
    model = "fake-embedder"

    def _vec(self, text: str) -> list[float]:
        norm = unicodedata.normalize("NFKD", text.lower())
        flat = "".join(c for c in norm if not unicodedata.combining(c))
        tokens = re.findall(r"[a-z0-9]{3,}", flat)
        vec = [0.0] * self.dim
        for token in tokens:
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            idx = digest[0] % self.dim
            vec[idx] += 1.0 + (digest[1] / 255.0)
        norm_v = math.sqrt(sum(x * x for x in vec)) or 1.0
        return [x / norm_v for x in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)


def _payload(result):
    """Extrai o valor útil de CallToolResult (structured ou JSON em content)."""
    structured = getattr(result, "structured_content", None)
    if isinstance(structured, dict) and "result" in structured:
        return structured["result"]
    if isinstance(structured, dict) and structured:
        return structured
    texts = []
    for block in result.content or []:
        texts.append(getattr(block, "text", "") or "")
    raw = "\n".join(t for t in texts if t).strip()
    if not raw:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return raw


class McpServerTest(unittest.TestCase):
    def setUp(self):
        self.store = BookingStore(ROOT / "data" / "agenda.json")
        chunks = chunk_knowledge_base(KB, split_faq=True)
        embedder = FakeEmbedder()
        texts = [f"{c['title']}\n{c['text']}" for c in chunks]
        index = {
            "chunks": chunks,
            "vectors": embedder.embed_documents(texts),
            "embedding_model": "fake",
            "split_faq": True,
            "chunk_version": 2,
        }
        self.server = create_mcp_server(
            self.store,
            knowledge_base=KB,
            embedder=embedder,
            index=index,
            seed_demo=True,
        )

    def test_lists_expected_tools(self):
        tools = asyncio.run(self.server.list_tools())
        names = {t.name for t in tools}
        self.assertEqual(
            names,
            {
                "consultar_disponibilidade",
                "listar_solicitacoes_pendentes",
                "aprovar_solicitacao",
                "recusar_solicitacao",
                "buscar_base_conhecimento",
            },
        )
        approve = next(t for t in tools if t.name == "aprovar_solicitacao")
        self.assertIn("OPERADOR HUMANO", approve.description or "")

    def test_seed_demo_pending_and_approve(self):
        pending = asyncio.run(self.server.call_tool("listar_solicitacoes_pendentes", {}))
        self.assertFalse(pending.is_error)
        data = _payload(pending)
        self.assertTrue(data)
        req_id = data[0]["id"]
        self.assertEqual(data[0]["status"], "pending")

        approved = asyncio.run(
            self.server.call_tool("aprovar_solicitacao", {"solicitacao_id": req_id})
        )
        self.assertFalse(approved.is_error)
        body = _payload(approved)
        self.assertEqual(body["status"], "confirmed")
        self.assertEqual(self.store.get_request(req_id)["status"], "confirmed")

    def test_recusar_libera_horario(self):
        # 09:30–10:15 está preso pelo seed demo; usa horário depois disso.
        req = self.store.create_request(
            "Outro", "+55 12 91111-0000", "combo", "2026-12-17", "11:00", "diego"
        )
        rejected = asyncio.run(
            self.server.call_tool(
                "recusar_solicitacao", {"solicitacao_id": req["id"]}
            )
        )
        body = _payload(rejected)
        self.assertEqual(body["status"], "rejected")
        starts = {
            slot["start"]
            for slot in self.store.available_slots("2026-12-17", "combo", "diego")
        }
        self.assertIn("11:00", starts)

    def test_consultar_disponibilidade_periodo(self):
        result = asyncio.run(
            self.server.call_tool(
                "consultar_disponibilidade",
                {
                    "data": "2026-12-17",
                    "servico": "combo",
                    "periodo": "manha",
                    "limite": 3,
                },
            )
        )
        slots = _payload(result)
        self.assertLessEqual(len(slots), 3)
        self.assertTrue(all(s["start"] < "12:00" for s in slots))

    def test_consultar_disponibilidade_erro_legivel(self):
        result = asyncio.run(
            self.server.call_tool(
                "consultar_disponibilidade",
                {"data": "2026-12-17", "servico": "servico-fantasma"},
            )
        )
        payload = _payload(result)
        self.assertIn("error", payload)
        self.assertNotIn("Traceback", payload["error"])

    def test_buscar_base_com_fake_embeddings(self):
        result = asyncio.run(
            self.server.call_tool(
                "buscar_base_conhecimento",
                {"pergunta": "Quanto custa o combo corte e barba?", "min_score": 0.01},
            )
        )
        payload = _payload(result)
        self.assertIn("answer", payload)
        self.assertIn("[fonte:", payload["answer"])
        self.assertFalse(payload.get("abstained"))


if __name__ == "__main__":
    unittest.main()
