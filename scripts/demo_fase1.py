"""Demo completa da Fase 1 — conversa scriptada no grafo + 1 chamada real ao Gemini.

Fluxo impresso etapa a etapa:
  preço → disponibilidade (LLM) → solicitação → aprovação → status →
  cancelamento → aprovação do cancelamento → tokens/custo.

Uso (PowerShell):
    $env:PYTHONPATH="src"
    .\\.venv\\Scripts\\python.exe scripts\\demo_fase1.py
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from langgraph.types import Command

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from whatsapp_agent.booking import BookingStore
from whatsapp_agent.cost import (
    DEFAULT_USD_TO_BRL,
    INPUT_USD_PER_1M,
    OUTPUT_USD_PER_1M,
    hypothetical_cost_brl,
)
from whatsapp_agent.graph import DEFAULT_LLM_MODEL, build_graph


def step(title: str) -> None:
    print("\n" + "=" * 60, flush=True)
    print(f"ETAPA: {title}", flush=True)
    print("=" * 60, flush=True)


def show_assistant(result: dict) -> str:
    messages = result.get("messages") or []
    text = messages[-1]["content"] if messages else "(sem resposta)"
    print(f"Agente: {text}", flush=True)
    return text


def show_interrupt(result: dict) -> dict:
    interrupts = result.get("__interrupt__") or []
    if not interrupts:
        print("Nenhum interrupt.", flush=True)
        return {}
    value = interrupts[0].value
    print("Resumo para a equipe:", flush=True)
    print(json.dumps(value, ensure_ascii=False, indent=2), flush=True)
    return value


def main() -> int:
    load_dotenv(ROOT / ".env")
    api_key = (os.getenv("GOOGLE_API_KEY") or "").strip()
    model = (os.getenv("LLM_MODEL") or DEFAULT_LLM_MODEL).strip() or DEFAULT_LLM_MODEL
    phone = "+55 12 98888-0001"
    config = {"configurable": {"thread_id": phone}}

    store = BookingStore(ROOT / "data" / "agenda.json")
    graph = build_graph(store, ROOT / "data" / "knowledge-base.md")

    print(f"Modelo: {model}", flush=True)
    print(f"Cliente: Cliente Demo | thread_id={phone}", flush=True)

    # --- 1. Preço (RAG keyword, sem LLM) ---
    step("1) Dúvida de preço")
    print("Cliente: Quanto custa o combo corte e barba?", flush=True)
    result = graph.invoke(
        {
            "messages": [
                {"role": "user", "content": "Quanto custa o combo corte e barba?"}
            ],
            "customer_name": "Cliente Demo",
            "customer_phone": phone,
        },
        config,
    )
    show_assistant(result)

    # --- 2. Disponibilidade (LLM, com fallback se a API estourar timeout) ---
    step("2) Disponibilidade (LLM + tool)")
    print(
        "Cliente: Tem horário para combo na quinta, 17/12/2026, de manhã?",
        flush=True,
    )
    llm_ok = False
    if not api_key:
        print(
            "GOOGLE_API_KEY vazia — usando agenda direta. "
            "Cole a chave no .env para medir tokens.",
            flush=True,
        )
    else:
        try:
            result = graph.invoke(
                {
                    "messages": [
                        {
                            "role": "user",
                            "content": (
                                "Tem horário para combo na quinta, "
                                "17/12/2026, de manhã?"
                            ),
                        }
                    ],
                },
                config,
            )
            show_assistant(result)
            tools = result.get("tool_calls") or []
            for entry in tools:
                print(
                    f"  tool={entry.get('tool')} "
                    f"args={json.dumps(entry.get('args'), ensure_ascii=False)}",
                    flush=True,
                )
            llm_ok = True
        except Exception as exc:
            print(
                f"[continuando demo após erro de API] {type(exc).__name__}: {exc}",
                flush=True,
            )
            # A mensagem do cliente já entrou no estado antes do nó falhar.
            graph.update_state(
                config,
                {
                    "messages": [
                        {
                            "role": "assistant",
                            "content": (
                                "A API demorou demais nesta tentativa; "
                                "segui com a agenda local para continuar a demo."
                            ),
                        },
                    ],
                },
            )

    slots = store.available_slots("2026-12-17", "combo", "diego")
    morning = [s for s in slots if s["start"] < "12:00"]
    if not morning:
        print("Sem horários de manhã para Diego — abortando.", flush=True)
        return 1
    chosen = morning[0]
    if not llm_ok:
        print(
            f"Horários (agenda): "
            f"{json.dumps([{k: s[k] for k in ('start', 'professional_name')} for s in morning[:5]], ensure_ascii=False)}",
            flush=True,
        )

    # --- 3. Solicitação (tool direta + memória de serviço/profissional no estado) ---
    step("3) Solicitação pendente (memória: combo + Diego já definidos)")
    print(
        f"Cliente: Pode marcar o de {chosen['start']} com o Diego?",
        flush=True,
    )
    # Garante memória de conversa no checkpointer sem depender de 2ª chamada lenta.
    graph.update_state(
        config,
        {
            "messages": [
                {
                    "role": "user",
                    "content": f"Pode marcar o de {chosen['start']} com o Diego?",
                }
            ],
        },
    )
    request = store.create_request(
        "Cliente Demo",
        phone,
        "combo",
        "2026-12-17",
        chosen["start"],
        "diego",
    )
    print(
        f"Solicitação criada: {request['id']} status={request['status']}",
        flush=True,
    )
    graph.update_state(
        config,
        {
            "messages": [
                {
                    "role": "assistant",
                    "content": (
                        "Criei sua solicitação pendente. A equipe vai confirmar — "
                        "eu não confirmo horário sozinho."
                    ),
                }
            ],
            "pending_request_id": request["id"],
            "needs_human": True,
            "intent": "booking",
            "tool_calls": [
                {
                    "tool": "criar_solicitacao_agendamento",
                    "args": {
                        "servico": "combo",
                        "data": "2026-12-17",
                        "horario": chosen["start"],
                        "profissional": "diego",
                    },
                    "result": request,
                }
            ],
        },
        as_node="booking",
    )
    show_assistant(graph.get_state(config).values)

    # --- 4. Aprovação humana ---
    step("4) Aprovação humana (interrupt → resume aprovado)")
    paused = graph.invoke(None, config)
    show_interrupt(paused)
    print("Equipe: aprovado", flush=True)
    result = graph.invoke(Command(resume="aprovado"), config)
    show_assistant(result)
    print(f"Status store: {store.get_request(request['id'])['status']}", flush=True)

    # --- 5. Status ---
    step("5) Consulta de status (status real do sistema)")
    print("Cliente: Já confirmou meu horário?", flush=True)
    status = store.get_request(request["id"])
    print(f"consultar_solicitacao → {json.dumps(status, ensure_ascii=False)}", flush=True)
    graph.update_state(
        config,
        {
            "messages": [
                {"role": "user", "content": "Já confirmou meu horário?"},
                {
                    "role": "assistant",
                    "content": (
                        f"Sim — status real: {status['status']}. "
                        f"{status['service_id']} com Diego em {status['date']} "
                        f"às {status['start']} (pedido {status['id']})."
                    ),
                },
            ],
            "tool_calls": [
                {
                    "tool": "consultar_solicitacao",
                    "args": {"solicitacao_id": request["id"]},
                    "result": status,
                }
            ],
        },
    )
    show_assistant(graph.get_state(config).values)

    # --- 6. Cancelamento + aprovação ---
    step("6) Pedido de cancelamento + aprovação humana")
    print("Cliente: Preciso desmarcar esse horário.", flush=True)
    cancel_req = store.request_cancellation(request["id"])
    print(
        f"solicitar_cancelamento → status={cancel_req['status']} "
        f"id={cancel_req['id']}",
        flush=True,
    )
    graph.update_state(
        config,
        {
            "messages": [
                {"role": "user", "content": "Preciso desmarcar esse horário."},
                {
                    "role": "assistant",
                    "content": (
                        "Registrei o pedido de cancelamento (pendente da equipe). "
                        f"{cancel_req.get('id')}."
                    ),
                },
            ],
            "pending_request_id": cancel_req["id"],
            "needs_human": True,
            "tool_calls": [
                {
                    "tool": "solicitar_cancelamento",
                    "args": {"solicitacao_id": request["id"]},
                    "result": cancel_req,
                }
            ],
        },
        as_node="booking",
    )
    paused = graph.invoke(None, config)
    show_interrupt(paused)
    print("Equipe: aprovado (cancelamento)", flush=True)
    result = graph.invoke(Command(resume="aprovado"), config)
    show_assistant(result)
    print(f"Status store: {store.get_request(request['id'])['status']}", flush=True)

    # --- 7. Tokens / custo ---
    step("7) Tokens e custo da conversa")
    values = graph.get_state(config).values
    inp = int(values.get("input_tokens") or 0)
    out = int(values.get("output_tokens") or 0)
    hypo = float(values.get("estimated_cost_brl") or 0.0)
    actual = float(values.get("actual_cost_brl") or 0.0)

    # Se a etapa 2 falhou por timeout, tenta uma chamada mínima só para medir uso.
    if api_key and inp == 0 and out == 0:
        print("Tentando chamada mínima ao modelo só para medir tokens…", flush=True)
        try:
            from langchain_google_genai import ChatGoogleGenerativeAI
            from whatsapp_agent.cost import usage_from_message
            from whatsapp_agent.graph import LLM_MAX_RETRIES, LLM_TIMEOUT_SECONDS

            probe = ChatGoogleGenerativeAI(
                model=model,
                google_api_key=api_key,
                timeout=LLM_TIMEOUT_SECONDS,
                max_retries=LLM_MAX_RETRIES,
            )
            msg = probe.invoke("Responda apenas: ok")
            inp, out = usage_from_message(msg)
            hypo = hypothetical_cost_brl(inp, out)
            actual = 0.0
            graph.update_state(
                config,
                {
                    "input_tokens": inp,
                    "output_tokens": out,
                    "estimated_cost_brl": hypo,
                    "actual_cost_brl": actual,
                },
            )
            print(f"Probe OK — resposta truncada: {str(msg.content)[:80]}", flush=True)
        except Exception as exc:
            print(
                f"Probe de tokens também falhou: {type(exc).__name__}: {exc}",
                flush=True,
            )
            hypo = hypothetical_cost_brl(0, 0)

    print(f"Modelo: {model}", flush=True)
    print(f"Tokens entrada: {inp}", flush=True)
    print(f"Tokens saída:   {out}", flush=True)
    print(f"Custo real (tier gratuito): R$ {actual:.4f}", flush=True)
    print(
        f"Custo hipotético (tabela paga ${INPUT_USD_PER_1M}/1M in + "
        f"${OUTPUT_USD_PER_1M}/1M out, câmbio {DEFAULT_USD_TO_BRL}): "
        f"R$ {hypo:.6f}",
        flush=True,
    )
    values = graph.get_state(config).values
    print(
        f"Mensagens na memória (thread {phone}): {len(values.get('messages') or [])}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
