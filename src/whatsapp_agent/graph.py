"""LangGraph — Phase 1 completa: tools, memória, custo e interrupt() humano."""

from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from .agent_tools import cancellation_policy_note, make_agent_tools
from .booking import BookingStore
from .cost import free_tier_actual_cost_brl, hypothetical_cost_brl, usage_from_message
from .rag import load_sections, search
from .state import AgentState

BOOKING_WORDS = (
    "agendar",
    "marcar",
    "horario",
    "horário",
    "disponivel",
    "disponível",
    "desmarcar",
    "cancelar",
    "solicitacao",
    "solicitação",
    "status",
    "confirmou",
    "confirmado",
)
HANDOFF_WORDS = ("humano", "pessoa", "atendente", "reclamacao", "reclamação")

DEFAULT_LLM_MODEL = "gemini-3.8-flash"
LLM_TIMEOUT_SECONDS = 30.0
LLM_MAX_RETRIES = 2

BOOKING_SYSTEM_PROMPT = """\
Você atende pelo WhatsApp de uma barbearia fictícia de demonstração \
(Barbearia Navalha & Cia).

Regras inegociáveis:
- Nunca invente horário, preço ou política; horário só vem da tool \
consultar_disponibilidade; status só de consultar_solicitacao.
- Você nunca confirma agendamento nem cancelamento; só cria pedidos pendentes \
(criar_solicitacao_agendamento / solicitar_cancelamento) para a equipe aprovar.
- Nome e telefone do cliente já estão no sistema — não invente; as tools usam \
o estado da conversa.
- Data relativa ("amanhã", "quinta") deve ser convertida para AAAA-MM-DD usando \
a data atual abaixo — nunca chute a data.
- Se o cliente mencionar manhã/tarde/noite, passe periodo=manha|tarde|noite.
- Use o histórico: se serviço/profissional/data já foram definidos, não peça de novo.
- Fora do escopo, reclamação ou pedido de pessoa: chame transferir_para_humano.

Data de hoje (use para converter datas relativas): {today}

Serviços válidos (id): combo, corte, barba, infantil, pigmentacao, sobrancelha, pezinho.
Profissionais (id): rafael, diego.
Responda em português do Brasil, de forma objetiva e cordial.
"""

HANDED_OFF_REPLY = (
    "Esta conversa já foi transferida para a equipe. "
    "O atendimento automático está encerrado aqui; aguarde um atendente."
)


def route(state: AgentState) -> str:
    if state.get("handed_off"):
        return "handoff"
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


def _invoke_llm(llm: Any, messages: list) -> AIMessage:
    """Chama o modelo; imprime o erro original e propaga (nunca engole)."""
    try:
        return llm.invoke(messages)
    except Exception as exc:
        print(f"[LLM ERRO] {type(exc).__name__}: {exc}", flush=True)
        raise


def _usage_update(ai_message: AIMessage) -> dict[str, Any]:
    inp, out = usage_from_message(ai_message)
    return {
        "input_tokens": inp,
        "output_tokens": out,
        "estimated_cost_brl": hypothetical_cost_brl(inp, out),
        "actual_cost_brl": free_tier_actual_cost_brl(),
    }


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

    def _sync_context(state: AgentState) -> None:
        customer_context["customer_name"] = state.get("customer_name") or ""
        customer_context["customer_phone"] = state.get("customer_phone") or ""
        customer_context["pending_request_id"] = state.get("pending_request_id") or ""

    def question_node(state: AgentState) -> AgentState:
        if state.get("handed_off"):
            return {
                "intent": "handoff",
                "needs_human": True,
                "handed_off": True,
                "messages": [{"role": "assistant", "content": HANDED_OFF_REPLY}],
            }
        query = state["messages"][-1]["content"]
        found = search(query, sections)
        if found:
            top = found[0]
            body = top["text"].strip().split("\n\n")[0].strip()
            if len(body) > 500:
                body = body[:500].rstrip() + "…"
            reply = f"{body}\n\n[fonte: {top['title']}]"
        else:
            reply = (
                "Não encontrei essa informação na base da barbearia. "
                "Posso transferir você para a equipe, se quiser."
            )
        return {
            "sources": found,
            "intent": "question",
            "messages": [{"role": "assistant", "content": reply}],
        }

    def booking_node(state: AgentState) -> AgentState:
        if state.get("handed_off"):
            return {
                "intent": "handoff",
                "needs_human": True,
                "handed_off": True,
                "messages": [{"role": "assistant", "content": HANDED_OFF_REPLY}],
            }

        api_key, model_name = _load_llm_settings()
        _sync_context(state)
        pending_id = state.get("pending_request_id")
        handed_off = False
        needs_human = False
        new_audit: list[dict] = []
        usage_acc = {
            "input_tokens": 0,
            "output_tokens": 0,
            "estimated_cost_brl": 0.0,
            "actual_cost_brl": 0.0,
        }

        if not api_key:
            reply = (
                "Modelo não configurado: cole sua GOOGLE_API_KEY gratuita "
                "do Google AI Studio no arquivo .env."
            )
            return {
                "intent": "booking",
                "messages": [{"role": "assistant", "content": reply}],
                "needs_human": True,
            }

        from langchain_google_genai import ChatGoogleGenerativeAI

        llm = ChatGoogleGenerativeAI(
            model=model_name,
            google_api_key=api_key,
            timeout=LLM_TIMEOUT_SECONDS,
            max_retries=LLM_MAX_RETRIES,
        ).bind_tools(agent_tools)

        today = date.today().isoformat()
        lc_messages = [
            SystemMessage(content=BOOKING_SYSTEM_PROMPT.format(today=today)),
            *_history_to_lc_messages(list(state.get("messages") or [])),
        ]

        ai_message = _invoke_llm(llm, lc_messages)
        for key, value in _usage_update(ai_message).items():
            usage_acc[key] = usage_acc.get(key, 0) + value

        for _ in range(6):
            if not ai_message.tool_calls:
                break
            lc_messages.append(ai_message)
            for call in ai_message.tool_calls:
                name = call["name"]
                args = dict(call.get("args") or {})
                if name in {
                    "criar_solicitacao_agendamento",
                    "consultar_solicitacao",
                    "solicitar_cancelamento",
                }:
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
                    except Exception as exc:  # noqa: BLE001 — devolve à LLM
                        print(
                            f"[TOOL ERRO] {name}: {type(exc).__name__}: {exc}",
                            flush=True,
                        )
                        result = {"error": str(exc)}

                if isinstance(result, dict) and not result.get("error"):
                    if name == "criar_solicitacao_agendamento" and result.get("id"):
                        pending_id = result["id"]
                        customer_context["pending_request_id"] = pending_id
                        needs_human = True
                    elif name == "solicitar_cancelamento" and result.get("id"):
                        pending_id = result["id"]
                        customer_context["pending_request_id"] = pending_id
                        needs_human = True
                    elif name == "transferir_para_humano" and result.get("handoff"):
                        handed_off = True

                new_audit.append({"tool": name, "args": args, "result": result})
                print(f"[tool] {name}({json.dumps(args, ensure_ascii=False)})", flush=True)
                lc_messages.append(
                    ToolMessage(
                        content=json.dumps(result, ensure_ascii=False, default=str),
                        tool_call_id=call["id"],
                        name=name,
                    )
                )
            ai_message = _invoke_llm(llm, lc_messages)
            for key, value in _usage_update(ai_message).items():
                usage_acc[key] = usage_acc.get(key, 0) + value

        reply = _assistant_text(ai_message) or (
            "Não consegui montar a resposta agora. Vou transferir para a equipe."
        )
        if handed_off and "equipe" not in reply.lower() and "atendente" not in reply.lower():
            reply = (
                f"{reply}\n\nTransferi você para a equipe. "
                "O atendimento automático foi encerrado nesta conversa."
            ).strip()

        update: AgentState = {
            "intent": "handoff" if handed_off else "booking",
            "messages": [{"role": "assistant", "content": reply}],
            "tool_calls": new_audit,
            "input_tokens": int(usage_acc["input_tokens"]),
            "output_tokens": int(usage_acc["output_tokens"]),
            "estimated_cost_brl": float(usage_acc["estimated_cost_brl"]),
            "actual_cost_brl": float(usage_acc["actual_cost_brl"]),
        }
        if pending_id:
            update["pending_request_id"] = pending_id
        if needs_human:
            update["needs_human"] = True
        if handed_off:
            update["handed_off"] = True
            update["needs_human"] = True
        return update

    def human_approval_node(state: AgentState) -> AgentState:
        request_id = state.get("pending_request_id")
        if not request_id:
            return {"needs_human": False}

        request = store.get_request(request_id)
        if request is None:
            return {
                "needs_human": True,
                "messages": [
                    {
                        "role": "assistant",
                        "content": (
                            "Não encontrei a solicitação pendente. "
                            "Vou pedir para a equipe verificar manualmente."
                        ),
                    }
                ],
            }

        status = request["status"]
        nome_prof = _professional_name(store, request["professional_id"])

        if status == "cancel_pending":
            summary = {
                "tipo": "aprovacao_cancelamento",
                "solicitacao_id": request["id"],
                "cliente": request["customer_name"],
                "telefone": request["customer_phone"],
                "servico": request["service_id"],
                "profissional": request["professional_id"],
                "profissional_nome": nome_prof,
                "data": request["date"],
                "horario": request["start"],
                "politica_cancelamento": cancellation_policy_note(store, request),
                "instrucao": (
                    "Retome com Command(resume='aprovado') ou Command(resume='recusado')."
                ),
            }
            print("[interrupt] aguardando decisão de CANCELAMENTO…", flush=True)
            print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
            decision = interrupt(summary)
            if _is_approved(decision):
                cancelled = store.approve(request_id)
                reply = (
                    f"Cancelamento confirmado pela equipe (pedido {cancelled['id']}). "
                    f"O horário de {cancelled['date']} às {cancelled['start']} "
                    f"com {nome_prof} foi liberado. "
                    f"{cancellation_policy_note(store, cancelled)}"
                )
                status_note = "cancelled"
            else:
                restored = store.reject(request_id)
                reply = (
                    "A equipe manteve o seu horário — o cancelamento não foi aprovado. "
                    f"Segue confirmado: {restored['service_id']} com {nome_prof} "
                    f"em {restored['date']} às {restored['start']}."
                )
                status_note = restored["status"]
        elif status == "pending":
            summary = {
                "tipo": "aprovacao_agendamento",
                "solicitacao_id": request["id"],
                "cliente": request["customer_name"],
                "telefone": request["customer_phone"],
                "servico": request["service_id"],
                "profissional": request["professional_id"],
                "profissional_nome": nome_prof,
                "data": request["date"],
                "horario": request["start"],
                "instrucao": (
                    "Retome com Command(resume='aprovado') ou Command(resume='recusado')."
                ),
            }
            print("[interrupt] aguardando decisão de AGENDAMENTO…", flush=True)
            print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
            decision = interrupt(summary)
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
        else:
            return {
                "needs_human": False,
                "messages": [
                    {
                        "role": "assistant",
                        "content": (
                            f"A solicitação {request_id} está com status "
                            f"'{status}' — nada pendente para a equipe agora."
                        ),
                    }
                ],
            }

        return {
            "needs_human": False,
            "pending_request_id": request_id,
            "messages": [{"role": "assistant", "content": reply}],
            "intent": "booking",
            "tool_calls": [
                {
                    "tool": "human_decision",
                    "args": {"decision": decision, "solicitacao_id": request_id},
                    "result": {"status": status_note},
                }
            ],
        }

    def handoff_node(state: AgentState) -> AgentState:
        # Já transferido: não retoma o automático — só reforça o encerramento.
        if state.get("handed_off"):
            reply = HANDED_OFF_REPLY
        else:
            reply = (
                "Vou te transferir para um atendente humano. "
                "O atendimento automático foi encerrado nesta conversa."
            )
        return {
            "intent": "handoff",
            "needs_human": True,
            "handed_off": True,
            "messages": [{"role": "assistant", "content": reply}],
        }

    def after_booking(state: AgentState) -> str:
        if state.get("handed_off"):
            return "handoff"
        request_id = state.get("pending_request_id")
        if request_id and state.get("needs_human"):
            request = store.get_request(request_id)
            if request and request["status"] in {"pending", "cancel_pending"}:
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
        {"human_approval": "human_approval", "handoff": "handoff", "end": END},
    )
    graph.add_edge("human_approval", END)
    graph.add_edge("handoff", END)

    if checkpointer is None:
        checkpointer = InMemorySaver()
    return graph.compile(checkpointer=checkpointer)
