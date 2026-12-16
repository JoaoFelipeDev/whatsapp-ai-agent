"""Simulated channel — no real WhatsApp number involved.

The agent logic stays channel-agnostic. A real channel (official WhatsApp
API or a dedicated-number gateway) is plugged in later, behind this same
interface, only after the agent works here.

Run the scripted demo (no API key needed):
    PYTHONPATH=src python -m whatsapp_agent.channel --demo
"""

from __future__ import annotations

import argparse
from pathlib import Path

from .booking import BookingStore
from .rag import load_sections, search
from .tools import make_tools

ROOT = Path(__file__).resolve().parents[2]


def demo() -> None:
    store = BookingStore(ROOT / "data/agenda.json")
    tools = make_tools(store)
    sections = load_sections(ROOT / "data/knowledge-base.md")

    print("Cliente: Quanto custa o combo corte e barba?")
    for section in search("quanto custa o combo corte e barba", sections, top_k=1):
        print(f"  [fonte: {section['title']}]")

    print("\nCliente: Tem horário para combo na quinta, 17/12/2026, de manhã?")
    slots = tools["consultar_disponibilidade"]("2026-12-17", "combo")
    morning = [slot for slot in slots if slot["start"] < "12:00"][:5]
    for slot in morning:
        print(f"  {slot['start']}–{slot['end']} com {slot['professional_name']}")

    first = morning[0]
    request = tools["criar_solicitacao_agendamento"](
        "Cliente Demo", "+55 12 90000-0000", "combo",
        first["date"], first["start"], first["professional_id"],
    )
    print(f"\nSolicitação criada: {request['id']} — status: {request['status']}")
    print("O agente NÃO confirma. A equipe aprova ou recusa (store.approve/reject).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="run the scripted demo")
    args = parser.parse_args()
    if args.demo:
        demo()
    else:
        parser.print_help()
