"""LangGraph — Phase 1: tool calling + human approval via interrupt().

The routing below is intentionally deterministic (keywords) so the graph
shape can be studied and tested before a classifier model is wired in.

TODO (Fase 1, conforme as aulas de LangChain/LangGraph):
  [ ] Trocar route() por classificação com LLM + saída estruturada
  [x] Ligar o modelo com bind_tools (disponibilidade + solicitação pendente)
  [ ] Prompt do sistema a partir de data/knowledge-base.md (regras do agente)
  [x] Checkpointer em memória com thread_id = telefone do cliente
  [ ] Registrar tokens/custo por conversa em state["estimated_cost_brl"]
  [x] interrupt() + Command(resume=...) para aprovação humana
  [ ] Ligar consultar_solicitacao / solicitar_cancelamento / transferir_para_humano
"""

from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from .agent_tools import make_agent_tools
from .booking import BookingStore
from .rag import load_sections, search
from .state import AgentState

BOOKING_WORDS = ("agendar", "marcar", "horario", "horário", "disponivel", "disponível", "desmarcar", "cancelar")
HANDOFF_WORDS = ("humano", "pessoa", "atendente", "reclamacao", "reclamação")

DEFAULT_LLM_MODEL = "gemini-3.8-flash"

BOOKING_SYSTEM_PROMPT = """\
Você atende pelo WhatsApp de uma barbearia fictícia de demonstração \
(Barbearia Navalha & Cia).

Regras inegociáveis:
- Nunca invente horário, preço ou política; horário só vem da tool \
consultar_disponibilidade.
- Você nunca confirma agendamento; no máximo cria uma solicitação pendente \
com criar_solicitacao_agendamento para a equipe aprovar.
- Nome e telefone do cliente já estão no sistema — não peça de novo nem invente; \
a tool de solicitação usa os dados do estado automaticamente.
- Data relativa ("amanhã", "quinta") deve ser convertida para data concreta \
(AAAA-MM-DD) antes de chamar a tool, usando a data atual abaixo — nunca \
chute a data.
- Se o cliente mencionar manhã/tarde/noite, passe periodo=manha|tarde|noite \
em consultar_disponibilidade para não listar o dia inteiro.
- Fora do escopo ou sem saber responder: diga que vai transferir para um humano.

Data de hoje (use para converter datas relativas): {today}

Serviços válidos (id): combo, corte, barba, infantil, pigmentacao, sobrancelha, pezinho.
Profissionais (id): rafael, diego.
Responda em português do Brasil, de forma objetiva e cordial.
"""


def route(state: AgentState) -> str:
    last = state["messages"][-1]["content"].lower() if state.get("messages") else ""
    if any(word in last for word in HANDOFF_WORDS):
        return "handoff"
    if any(word in last for word in BOOKING_WORDS):
        return "booking"
    return "question"


def _load_llm_settings() -> tuple[str, str]:
    load_dotenv()
    api_key = (os.getenv("GOOGLE_API_KEY") or "").strip()
    model = (os.getenv("LLM_MODEL") or DEFAULT_LLM_MODEL).strip() or DEFAULT_LLM_MODEL
    return api_key, model


def _history_to_lc_messages(messages: list[dict]) -> list:
    converted = []
    for item in messages:
        role = (item.get("role") or "user").lower()
        content = item.get("content", "")
        if role in {"assistant", "ai", "agente", "model"}:
            converted.append(AIMessage(content=content))
        elif role == "system":
            converted.append(SystemMessage(content=content))
        else:
            converted.append(HumanMessage(content=content))
    return converted


def _assistant_text(message: AIMessage) -> str:
    content = message.content
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and block.get("type") == "text":
                parts.append(str(block.get("text", "")))
        return "".join(parts)
    return str(content)


def _is_approved(decision: Any) -> bool:
    if isinstance(decision, dict):
        decision = decision.get("decision", decision.get("aprovado", decision))
    if isinstance(decision, bool):
        return decision
    return str(decision).strip().lower() in {
        "aprovado",
        "aprovada",
        "approve",
        "approved",
        "sim",
        "yes",
        "true",
        "1",
    }


def _professional_name(store: BookingStore, professional_id: str) -> str:
    for professional in store.agenda.get("profissionais", []):
        if professional["id"] == professional_id:
            return professional["nome"]
    return professional_id


def _thread_config(state: AgentState | None = None, phone: str | None = None) -> dict:
    thread_id = phone or (state or {}).get("customer_phone") or "anon"
    return {"configurable": {"thread_id": thread_id}}


def build_graph(
    store: BookingStore,
    knowledge_base: str | Path,
    checkpointer: Any | None = None,
):
    """Compile the graph with an in-memory checkpointer (required for interrupt)."""
    try:
        from langgraph.checkpoint.memory import InMemorySaver
        from langgraph.graph import END, START, StateGraph
        from langgraph.types import interrupt
    except ImportError as error:  # pragma: no cover
        raise RuntimeError(
            "langgraph is not installed yet: pip install -e . (inside a venv)"
        ) from error

    sections = load_sections(knowledge_base)
    customer_context: dict[str, Any] = {}
    agent_tools = make_agent_tools(store, customer_context)
    tools_by_name = {t.name: t for t in agent_tools}

    def question_node(state: AgentState) -> AgentState:
        query = state["messages"][-1]["content"]
        found = search(query, sections)
        # TODO: gerar a resposta com o LLM usando apenas `found`, citando a fonte.
        return {"sources": found, "intent": "question"}

    def booking_node(state: AgentState) -> AgentState:
        api_key, model_name = _load_llm_settings()
        history = list(state.get("messages") or [])
        audit = list(state.get("tool_calls") or [])
        customer_context["customer_name"] = state.get("customer_name") or ""
        customer_context["customer_phone"] = state.get("customer_phone") or ""
        pending_id = state.get("pending_request_id")

        if not api_key:
            reply = (
                "Modelo não configurado: cole sua GOOGLE_API_KEY gratuita "
                "do Google AI Studio no arquivo .env."
            )
            return {
                "intent": "booking",
                "messages": history + [{"role": "assistant", "content": reply}],
                "needs_human": True,
                "tool_calls": audit,
            }

        from langchain_google_genai import ChatGoogleGenerativeAI

        llm = ChatGoogleGenerativeAI(
            model=model_name,
            google_api_key=api_key,
        ).bind_tools(agent_tools)

        today = date.today().isoformat()
        lc_messages = [
            SystemMessage(content=BOOKING_SYSTEM_PROMPT.format(today=today)),
            *_history_to_lc_messages(history),
        ]

        ai_message = llm.invoke(lc_messages)
        # Loop ReAct simples: modelo -> tool(s) -> modelo, até resposta final.
        for _ in range(6):
            if not ai_message.tool_calls:
                break
            lc_messages.append(ai_message)
            for call in ai_message.tool_calls:
                name = call["name"]
                args = dict(call.get("args") or {})
                # Nome/telefone nunca vêm do modelo — só do estado.
                if name == "criar_solicitacao_agendamento":
                    args.pop("nome_cliente", None)
                    args.pop("telefone", None)
                    args.pop("customer_name", None)
                    args.pop("customer_phone", None)
                tool = tools_by_name.get(name)
                if tool is None:
                    result: object = {"error": f"tool desconhecida: {name}"}
                else:
                    try:
                        result = tool.invoke(args)
                    except Exception as exc:  # noqa: BLE001 — devolver erro à LLM
                        result = {"error": str(exc)}
                if (
                    name == "criar_solicitacao_agendamento"
                    and isinstance(result, dict)
                    and result.get("id")
                    and not result.get("error")
                ):
                    pending_id = result["id"]
                audit.append({"tool": name, "args": args, "result": result})
                lc_messages.append(
                    ToolMessage(
                        content=json.dumps(result, ensure_ascii=False, default=str),
                        tool_call_id=call["id"],
                        name=name,
                    )
                )
            ai_message = llm.invoke(lc_messages)

        reply = _assistant_text(ai_message) or (
            "Não consegui montar a resposta agora. Vou transferir para a equipe."
        )
        update: AgentState = {
            "intent": "booking",
            "messages": history + [{"role": "assistant", "content": reply}],
            "tool_calls": audit,
        }
        if pending_id:
            update["pending_request_id"] = pending_id
            update["needs_human"] = True
        return update

    def human_approval_node(state: AgentState) -> AgentState:
        request_id = state.get("pending_request_id")
        history = list(state.get("messages") or [])
        if not request_id:
            return {"needs_human": False}

        request = store.get_request(request_id)
        if request is None:
            reply = (
                "Não encontrei a solicitação pendente. "
                "Vou pedir para a equipe verificar manualmente."
            )
            return {
                "needs_human": True,
                "messages": history + [{"role": "assistant", "content": reply}],
            }

        summary = {
            "tipo": "aprovacao_agendamento",
            "solicitacao_id": request["id"],
            "cliente": request["customer_name"],
            "telefone": request["customer_phone"],
            "servico": request["service_id"],
            "profissional": request["professional_id"],
            "profissional_nome": _professional_name(store, request["professional_id"]),
            "data": request["date"],
            "horario": request["start"],
            "instrucao": (
                "Retome com Command(resume='aprovado') ou Command(resume='recusado')."
            ),
        }
        # Primeira passagem: pausa. Retomada: interrupt() devolve a decisão.
        decision = interrupt(summary)

        nome_prof = _professional_name(store, request["professional_id"])
        if _is_approved(decision):
            confirmed = store.approve(request_id)
            reply = (
                f"Seu horário foi confirmado! {confirmed['service_id']} com "
                f"{nome_prof} em {confirmed['date']} às {confirmed['start']}. "
                f"(pedido {confirmed['id']})"
            )
            status_note = "confirmed"
        else:
            rejected = store.reject(request_id)
            reply = (
                "Infelizmente não conseguimos confirmar esse horário — "
                "a equipe recusou a solicitação e o horário foi liberado. "
                "Quer que eu busque outra opção para você?"
            )
            status_note = rejected["status"]

        return {
            "needs_human": False,
            "pending_request_id": request_id,
            "messages": history + [{"role": "assistant", "content": reply}],
            "intent": "booking",
            "tool_calls": list(state.get("tool_calls") or [])
            + [
                {
                    "tool": "human_decision",
                    "args": {"decision": decision, "solicitacao_id": request_id},
                    "result": {"status": status_note},
                }
            ],
        }

    def handoff_node(state: AgentState) -> AgentState:
        return {"intent": "handoff", "needs_human": True}

    def after_booking(state: AgentState) -> str:
        if state.get("pending_request_id"):
            return "human_approval"
        return "end"

    graph = StateGraph(AgentState)
    graph.add_node("question", question_node)
    graph.add_node("booking", booking_node)
    graph.add_node("human_approval", human_approval_node)
    graph.add_node("handoff", handoff_node)
    graph.add_conditional_edges(
        START, route, {"question": "question", "booking": "booking", "handoff": "handoff"}
    )
    graph.add_edge("question", END)
    graph.add_conditional_edges(
        "booking",
        after_booking,
        {"human_approval": "human_approval", "end": END},
    )
    graph.add_edge("human_approval", END)
    graph.add_edge("handoff", END)

    if checkpointer is None:
        checkpointer = InMemorySaver()
    return graph.compile(checkpointer=checkpointer)
