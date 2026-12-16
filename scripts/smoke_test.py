"""Smoke test da primeira tool calling (consultar_disponibilidade).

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
        print("GOOGLE_API_KEY vazia no .env.")
        print("Único passo que falta: cole sua chave gratuita do Google AI Studio em GOOGLE_API_KEY.")
        print("Depois rode de novo:")
        print('  $env:PYTHONPATH="src"; .\\.venv\\Scripts\\python.exe scripts\\smoke_test.py')
        return 1

    store = BookingStore(ROOT / "data" / "agenda.json")
    graph = build_graph(store, ROOT / "data" / "knowledge-base.md")
    phone = "+55 12 90000-0000"
    config = {"configurable": {"thread_id": phone}}

    pergunta = "Tem horário para combo na quinta, 17/12/2026, de manhã?"
    print(f"Modelo: {model}")
    print(f"Cliente: {pergunta}")
    print("-" * 60)

    result = graph.invoke(
        {
            "messages": [{"role": "user", "content": pergunta}],
            "customer_name": "Cliente Demo",
            "customer_phone": phone,
        },
        config,
    )

    tool_calls = result.get("tool_calls") or []
    if not tool_calls:
        print("Nenhuma tool foi chamada.")
    for i, entry in enumerate(tool_calls, start=1):
        print(f"Tool #{i}: {entry.get('tool')}")
        print(f"Argumentos: {json.dumps(entry.get('args'), ensure_ascii=False)}")
        print(
            "Retorno da tool:",
            json.dumps(entry.get("result"), ensure_ascii=False, indent=2, default=str),
        )
        print("-" * 60)

    messages = result.get("messages") or []
    final = messages[-1]["content"] if messages else "(sem resposta)"
    print("Resposta final do modelo:")
    print(final)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
