"""Smoke test: interrupt() + Command(resume=...) para aprovação e recusa.

Não chama a API do modelo. Imprime cada etapa conforme acontece.

Uso (PowerShell, na raiz do repositório):
    $env:PYTHONPATH="src"
    .\\.venv\\Scripts\\python.exe scripts\\smoke_test_aprovacao.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from langgraph.types import Command

from whatsapp_agent.booking import BookingStore
from whatsapp_agent.graph import build_graph


def _print_interrupt(result: dict) -> dict:
    interrupts = result.get("__interrupt__") or []
    if not interrupts:
        print("Nenhum interrupt recebido.", flush=True)
        return {}
    value = interrupts[0].value
    print("Resumo para a equipe (interrupt):", flush=True)
    print(json.dumps(value, ensure_ascii=False, indent=2), flush=True)
    return value


def _run_path(label: str, decision: str, phone: str, start: str) -> None:
    print("=" * 60, flush=True)
    print(f"Caminho: {label} (resume={decision!r})", flush=True)
    print("=" * 60, flush=True)

    print("[1] Montando store + grafo…", flush=True)
    store = BookingStore(ROOT / "data" / "agenda.json")
    graph = build_graph(store, ROOT / "data" / "knowledge-base.md")
    config = {"configurable": {"thread_id": phone}}

    print("[2] Criando solicitação pendente…", flush=True)
    request = store.create_request(
        "Cliente Demo",
        phone,
        "combo",
        "2026-12-17",
        start,
        "diego",
    )
    print(f"    id={request['id']} status={request['status']}", flush=True)

    print("[3] Posicionando grafo após booking…", flush=True)
    graph.update_state(
        config,
        {
            "messages": [
                {
                    "role": "user",
                    "content": f"Pode marcar combo dia 17/12/2026 às {start} com o Diego?",
                },
                {
                    "role": "assistant",
                    "content": "Criei uma solicitação pendente. A equipe vai confirmar.",
                },
            ],
            "customer_name": "Cliente Demo",
            "customer_phone": phone,
            "pending_request_id": request["id"],
            "intent": "booking",
            "needs_human": True,
            "tool_calls": [
                {
                    "tool": "criar_solicitacao_agendamento",
                    "args": {
                        "servico": "combo",
                        "data": "2026-12-17",
                        "horario": start,
                        "profissional": "diego",
                    },
                    "result": request,
                }
            ],
        },
        as_node="booking",
    )

    print("[4] invoke → interrupt…", flush=True)
    paused = graph.invoke(None, config)
    summary = _print_interrupt(paused)
    assert summary.get("solicitacao_id") == request["id"]

    print(f"[5] Equipe decide: {decision}", flush=True)
    final = graph.invoke(Command(resume=decision), config)
    messages = final.get("messages") or []
    reply = messages[-1]["content"] if messages else "(sem resposta)"
    status = store.get_request(request["id"])["status"]
    print(f"[6] Status no store: {status}", flush=True)
    print("Resposta ao cliente:", flush=True)
    print(reply, flush=True)
    print(flush=True)


def main() -> int:
    _run_path("APROVAÇÃO", "aprovado", "+55 12 90000-0001", "09:30")
    _run_path("RECUSA", "recusado", "+55 12 90000-0002", "09:45")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
