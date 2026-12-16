"""Smoke test da tool calling (consultar_disponibilidade) com etapas impressas.

Uso (PowerShell, na raiz do repositório):
    $env:PYTHONPATH="src"
    .\\.venv\\Scripts\\python.exe scripts\\smoke_test.py
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from whatsapp_agent.booking import BookingStore
from whatsapp_agent.graph import DEFAULT_LLM_MODEL, build_graph


def main() -> int:
    load_dotenv(ROOT / ".env")
    api_key = (os.getenv("GOOGLE_API_KEY") or "").strip()
    model = (os.getenv("LLM_MODEL") or DEFAULT_LLM_MODEL).strip() or DEFAULT_LLM_MODEL

    if not api_key:
        print("GOOGLE_API_KEY vazia no .env.", flush=True)
        print(
            "Único passo que falta: cole sua chave gratuita do Google AI Studio "
            "em GOOGLE_API_KEY.",
            flush=True,
        )
        return 1

    print(f"[1/4] Modelo={model}", flush=True)
    store = BookingStore(ROOT / "data" / "agenda.json")
    graph = build_graph(store, ROOT / "data" / "knowledge-base.md")
    phone = "+55 12 90000-0000"
    config = {"configurable": {"thread_id": phone}}

    pergunta = "Tem horário para combo na quinta, 17/12/2026, de manhã?"
    print(f"[2/4] Cliente: {pergunta}", flush=True)
    print("[3/4] Invocando grafo (timeout 30s, max_retries 2)…", flush=True)

    try:
        result = graph.invoke(
            {
                "messages": [{"role": "user", "content": pergunta}],
                "customer_name": "Cliente Demo",
                "customer_phone": phone,
            },
            config,
        )
    except Exception as exc:
        print(f"[FALHA] {type(exc).__name__}: {exc}", flush=True)
        raise

    print("[4/4] Resultado", flush=True)
    tool_calls = result.get("tool_calls") or []
    if not tool_calls:
        print("Nenhuma tool foi chamada.", flush=True)
    for i, entry in enumerate(tool_calls, start=1):
        print(f"Tool #{i}: {entry.get('tool')}", flush=True)
        print(f"Argumentos: {json.dumps(entry.get('args'), ensure_ascii=False)}", flush=True)
        print(
            "Retorno da tool:",
            json.dumps(entry.get("result"), ensure_ascii=False, indent=2, default=str),
            flush=True,
        )

    messages = result.get("messages") or []
    final = messages[-1]["content"] if messages else "(sem resposta)"
    print("Resposta final do modelo:", flush=True)
    print(final, flush=True)
    print(
        f"Tokens in/out: {result.get('input_tokens', 0)}/"
        f"{result.get('output_tokens', 0)} | "
        f"custo real R$ {result.get('actual_cost_brl', 0)} | "
        f"hipotético R$ {result.get('estimated_cost_brl', 0)}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
