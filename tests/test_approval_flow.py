"""Fluxo de aprovação/recusa via interrupt() — sem chamar a API do modelo."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from langgraph.types import Command

from whatsapp_agent.agent_tools import filter_slots, make_agent_tools
from whatsapp_agent.booking import BookingStore
from whatsapp_agent.graph import build_graph

ROOT = Path(__file__).resolve().parents[1]


class SlotFilterTest(unittest.TestCase):
    def setUp(self):
        self.store = BookingStore(ROOT / "data/agenda.json")
        self.tools = make_agent_tools(self.store, {"customer_name": "Ana", "customer_phone": "+55 11"})

    def test_periodo_manha_limits_results(self):
        tool = next(t for t in self.tools if t.name == "consultar_disponibilidade")
        slots = tool.invoke(
            {"data": "2026-12-17", "servico": "combo", "periodo": "manha", "limite": 5}
        )
        self.assertLessEqual(len(slots), 5)
        self.assertTrue(slots)
        self.assertTrue(all(slot["start"] < "12:00" for slot in slots))

    def test_filter_slots_helper(self):
        raw = self.store.available_slots("2026-12-17", "combo")
        morning = filter_slots(raw, periodo="manhã", limite=3)
        self.assertEqual(len(morning), 3)
        self.assertTrue(all(slot["start"] < "12:00" for slot in morning))


class ApprovalFlowTest(unittest.TestCase):
    def _seed_pending(self, phone: str, start: str):
        store = BookingStore(ROOT / "data/agenda.json")
        graph = build_graph(store, ROOT / "data/knowledge-base.md")
        config = {"configurable": {"thread_id": phone}}
        request = store.create_request(
            "Cliente Teste", phone, "combo", "2026-12-17", start, "diego"
        )
        graph.update_state(
            config,
            {
                "messages": [
                    {"role": "user", "content": "quero marcar"},
                    {"role": "assistant", "content": "solicitação pendente"},
                ],
                "customer_name": "Cliente Teste",
                "customer_phone": phone,
                "pending_request_id": request["id"],
                "intent": "booking",
                "needs_human": True,
            },
            as_node="booking",
        )
        return store, graph, config, request

    def test_approve_via_interrupt_resume(self):
        store, graph, config, request = self._seed_pending("+55 12 91111-0001", "11:00")
        paused = graph.invoke(None, config)
        interrupts = paused.get("__interrupt__") or []
        self.assertEqual(len(interrupts), 1)
        self.assertEqual(interrupts[0].value["solicitacao_id"], request["id"])
        self.assertEqual(interrupts[0].value["cliente"], "Cliente Teste")
        self.assertEqual(interrupts[0].value["telefone"], "+55 12 91111-0001")

        final = graph.invoke(Command(resume="aprovado"), config)
        self.assertEqual(store.get_request(request["id"])["status"], "confirmed")
        self.assertIn("confirmado", final["messages"][-1]["content"].lower())
        self.assertFalse(final.get("needs_human"))

    def test_reject_via_interrupt_resume(self):
        store, graph, config, request = self._seed_pending("+55 12 91111-0002", "11:15")
        paused = graph.invoke(None, config)
        self.assertTrue(paused.get("__interrupt__"))

        final = graph.invoke(Command(resume="recusado"), config)
        self.assertEqual(store.get_request(request["id"])["status"], "rejected")
        # horário liberado de novo
        starts = {
            slot["start"]
            for slot in store.available_slots("2026-12-17", "combo", "diego")
        }
        self.assertIn("11:15", starts)
        self.assertIn("liberado", final["messages"][-1]["content"].lower())

    def test_criar_solicitacao_uses_state_customer_not_model_args(self):
        store = BookingStore(ROOT / "data/agenda.json")
        context = {"customer_name": "Maria Estado", "customer_phone": "+55 12 93333-0000"}
        tools = make_agent_tools(store, context)
        create = next(t for t in tools if t.name == "criar_solicitacao_agendamento")
        created = create.invoke(
            {
                "servico": "corte",
                "data": "2026-12-17",
                "horario": "09:00",
                "profissional": "rafael",
            }
        )
        self.assertEqual(created["status"], "pending")
        self.assertEqual(created["customer_name"], "Maria Estado")
        self.assertEqual(created["customer_phone"], "+55 12 93333-0000")


if __name__ == "__main__":
    unittest.main()
