"""LangGraph skeleton — Phase 1 of the study checklist.

The routing below is intentionally deterministic (keywords) so the graph
shape can be studied and tested before a model is wired in.

TODO (Fase 1, conforme as aulas de LangChain/LangGraph):
  [ ] Trocar route() por classificação com LLM + saída estruturada
  [ ] Ligar o modelo com bind_tools usando tools.make_tools()
  [ ] Prompt do sistema a partir de data/knowledge-base.md (regras do agente)
  [ ] Checkpointer persistente por telefone do cliente (memória de conversa)
  [ ] Registrar tokens/custo por conversa em state["estimated_cost_brl"]
"""

from __future__ import annotations

from pathlib import Path

from .booking import BookingStore
from .rag import load_sections, search
from .state import AgentState

BOOKING_WORDS = ("agendar", "marcar", "horario", "horário", "disponivel", "disponível", "desmarcar", "cancelar")
HANDOFF_WORDS = ("humano", "pessoa", "atendente", "reclamacao", "reclamação")


def route(state: AgentState) -> str:
    last = state["messages"][-1]["content"].lower() if state.get("messages") else ""
    if any(word in last for word in HANDOFF_WORDS):
        return "handoff"
    if any(word in last for word in BOOKING_WORDS):
        return "booking"
    return "question"


def build_graph(store: BookingStore, knowledge_base: str | Path):
    """Compile the graph. Requires langgraph installed (see pyproject.toml)."""
    try:
        from langgraph.graph import END, START, StateGraph
    except ImportError as error:  # pragma: no cover
        raise RuntimeError(
            "langgraph is not installed yet: pip install -e . (inside a venv)"
        ) from error

    sections = load_sections(knowledge_base)

    def question_node(state: AgentState) -> AgentState:
        query = state["messages"][-1]["content"]
        found = search(query, sections)
        # TODO: gerar a resposta com o LLM usando apenas `found`, citando a fonte.
        return {"sources": found, "intent": "question"}

    def booking_node(state: AgentState) -> AgentState:
        # TODO: LLM com tools (consultar_disponibilidade etc.).
        # Ao criar uma solicitação, preencher pending_request_id e seguir
        # para human_approval — nunca confirmar direto.
        return {"intent": "booking"}

    def human_approval_node(state: AgentState) -> AgentState:
        # TODO: usar interrupt() do LangGraph para pausar até a equipe
        # aprovar/recusar via store.approve()/store.reject().
        return {"needs_human": True}

    def handoff_node(state: AgentState) -> AgentState:
        return {"intent": "handoff", "needs_human": True}

    graph = StateGraph(AgentState)
    graph.add_node("question", question_node)
    graph.add_node("booking", booking_node)
    graph.add_node("human_approval", human_approval_node)
    graph.add_node("handoff", handoff_node)
    graph.add_conditional_edges(
        START, route, {"question": "question", "booking": "booking", "handoff": "handoff"}
    )
    graph.add_edge("question", END)
    graph.add_edge("booking", "human_approval")
    graph.add_edge("human_approval", END)
    graph.add_edge("handoff", END)
    return graph.compile()
