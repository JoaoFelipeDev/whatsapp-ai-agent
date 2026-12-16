"""Servidor MCP local (stdio) — Fase 3.

Expõe agenda/aprovação/RAG para o operador no Cursor.
Aprovar/recusar são ferramentas da EQUIPE HUMANA, não do agente WhatsApp.

Importante: NÃO use print() no stdout — stdout é o canal do protocolo MCP.
Logs só em stderr.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from mcp.server import MCPServer

from .agent_tools import DEFAULT_SLOT_LIMIT, filter_slots
from .booking import BookingStore
from .vector_rag import (
    DEFAULT_MIN_SCORE,
    DEFAULT_TOP_K,
    answer_from_hits,
    build_or_load_index,
    make_google_embedder,
    vector_search,
)

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_AGENDA = ROOT / "data" / "agenda.json"
DEFAULT_KB = ROOT / "data" / "knowledge-base.md"


def _log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def _err(message: str) -> dict[str, str]:
    return {"error": message}


def seed_demo_pending(store: BookingStore) -> dict:
    """Cria uma solicitação pendente de exemplo para a demo MCP."""
    return store.create_request(
        "Cliente Demo",
        "+55 12 90000-0000",
        "combo",
        "2026-12-17",
        "09:30",
        "diego",
    )


def create_mcp_server(
    store: BookingStore | None = None,
    *,
    agenda_path: Path | None = None,
    knowledge_base: Path | None = None,
    embedder: Any | None = None,
    index: dict[str, Any] | None = None,
    seed_demo: bool = True,
) -> MCPServer:
    """Monta o MCPServer com store/RAG injetáveis (testes sem API)."""
    active_store = store or BookingStore(agenda_path or DEFAULT_AGENDA)
    kb_path = Path(knowledge_base or DEFAULT_KB)
    demo_request: dict | None = None
    if seed_demo and not active_store.list_pending():
        try:
            demo_request = seed_demo_pending(active_store)
            _log(
                f"[mcp] solicitação demo pendente: {demo_request['id']} "
                f"(combo Diego 2026-12-17 09:30)"
            )
        except Exception as exc:  # noqa: BLE001
            _log(f"[mcp] não foi possível semear demo pendente: {exc}")

    # Estado local deste processo — NÃO compartilhado com o agente WhatsApp.
    rag_embedder = embedder
    rag_index = index

    server = MCPServer(
        name="navalha-mcp",
        title="Barbearia Navalha & Cia (MCP operador)",
        description=(
            "Ferramentas locais de agenda, fila de aprovação e base de "
            "conhecimento para o operador humano no Cursor. "
            "Aprovar/recusar NÃO são tools do agente WhatsApp."
        ),
        version="0.3.0",
    )

    @server.tool()
    def consultar_disponibilidade(
        data: str,
        servico: str,
        profissional: str | None = None,
        periodo: str | None = None,
        limite: int = DEFAULT_SLOT_LIMIT,
    ) -> list[dict] | dict:
        """Lista horários LIVRES na agenda fictícia (só leitura).

        Args:
            data: Data no formato AAAA-MM-DD (ex.: 2026-12-17).
            servico: Id do serviço (combo, corte, barba, infantil, pigmentacao,
                sobrancelha, pezinho).
            profissional: Id opcional (rafael, diego).
            periodo: Opcional — manha, tarde ou noite.
            limite: Máximo de horários a devolver (padrão 8).

        Returns:
            Lista de slots livres ou {"error": "..."} se o argumento for inválido.
        """
        try:
            slots = active_store.available_slots(data, servico, profissional)
            return filter_slots(slots, periodo=periodo, limite=limite)
        except Exception as exc:  # noqa: BLE001
            return _err(
                f"consultar_disponibilidade falhou: {exc}. "
                "Confira data AAAA-MM-DD e o id do serviço."
            )

    @server.tool()
    def listar_solicitacoes_pendentes() -> list[dict] | dict:
        """Lista a fila de aprovação (pending e cancel_pending). Só leitura.

        Destinada ao OPERADOR HUMANO no Cursor para ver o que aguarda decisão.
        Não confirma nem cancela nada.

        Returns:
            Lista de solicitações pendentes neste processo MCP.
        """
        try:
            return active_store.list_pending()
        except Exception as exc:  # noqa: BLE001
            return _err(f"listar_solicitacoes_pendentes falhou: {exc}")

    @server.tool()
    def aprovar_solicitacao(solicitacao_id: str) -> dict:
        """Aprova uma solicitação pendente — ação do OPERADOR HUMANO no Cursor.

        NÃO use como tool do agente WhatsApp. Quem decide é a equipe.
        Se status=pending → confirmed; se cancel_pending → cancelled
        (horário liberado).

        Args:
            solicitacao_id: Id da solicitação (ex.: req-abcd1234).

        Returns:
            Solicitação atualizada ou {"error": "..."}.
        """
        try:
            return active_store.approve(solicitacao_id)
        except Exception as exc:  # noqa: BLE001
            return _err(
                f"aprovar_solicitacao falhou: {exc}. "
                "Use listar_solicitacoes_pendentes para ver ids válidos."
            )

    @server.tool()
    def recusar_solicitacao(solicitacao_id: str) -> dict:
        """Recusa uma solicitação pendente — ação do OPERADOR HUMANO no Cursor.

        NÃO use como tool do agente WhatsApp. Quem decide é a equipe.
        Se status=pending → rejected (horário libera); se cancel_pending →
        volta a confirmed.

        Args:
            solicitacao_id: Id da solicitação (ex.: req-abcd1234).

        Returns:
            Solicitação atualizada ou {"error": "..."}.
        """
        try:
            return active_store.reject(solicitacao_id)
        except Exception as exc:  # noqa: BLE001
            return _err(
                f"recusar_solicitacao falhou: {exc}. "
                "Use listar_solicitacoes_pendentes para ver ids válidos."
            )

    @server.tool()
    def buscar_base_conhecimento(
        pergunta: str,
        top_k: int = DEFAULT_TOP_K,
        min_score: float = DEFAULT_MIN_SCORE,
    ) -> dict:
        """Busca vetorial na base fictícia com citação de fonte.

        Reusa o cache de embeddings em .cache/ quando disponível.
        Responde só com trechos recuperados; abaixo do limiar, abstém.

        Args:
            pergunta: Pergunta em português sobre a barbearia.
            top_k: Quantidade máxima de trechos (padrão 3).
            min_score: Limiar mínimo de similaridade (padrão 0.45).

        Returns:
            {"answer": "...", "sources": [...], "abstained": bool} ou {"error": "..."}.
        """
        nonlocal rag_embedder, rag_index
        try:
            if not pergunta or not pergunta.strip():
                return _err("pergunta vazia — informe o texto a buscar.")
            if rag_embedder is None:
                rag_embedder = make_google_embedder()
            if rag_index is None:
                rag_index = build_or_load_index(kb_path, rag_embedder)
            hits = vector_search(
                pergunta.strip(),
                rag_index,
                rag_embedder,
                top_k=top_k,
                min_score=min_score,
            )
            result = answer_from_hits(pergunta, hits)
            result["mode"] = "vector"
            return result
        except Exception as exc:  # noqa: BLE001
            return _err(
                f"buscar_base_conhecimento falhou: {exc}. "
                "Verifique GOOGLE_API_KEY e o cache em .cache/."
            )

    # Anexa referências úteis para testes (não faz parte do protocolo).
    server._navalha_store = active_store  # type: ignore[attr-defined]
    server._navalha_demo_request = demo_request  # type: ignore[attr-defined]
    return server


def main() -> None:
    _log("[mcp] iniciando servidor stdio navalha-mcp…")
    _log(
        "[mcp] ferramentas: consultar_disponibilidade, "
        "listar_solicitacoes_pendentes, aprovar_solicitacao, "
        "recusar_solicitacao, buscar_base_conhecimento"
    )
    _log(
        "[mcp] aprovar/recusar = OPERADOR HUMANO no Cursor "
        "(não são tools do agente WhatsApp)"
    )
    server = create_mcp_server(seed_demo=True)
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
