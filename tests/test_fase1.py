"""Fase 1: cancelamento, status, handoff e memória — sem API do modelo."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from langgraph.types import Command

from whatsapp_agent.agent_tools import cancellation_policy_note, make_agent_tools
from whatsapp_agent.booking import BookingStore
from whatsapp_agent.cost import free_tier_actual_cost_brl, hypothetical_cost_brl
from whatsapp_agent.graph import build_graph

ROOT = Path(__file__).resolve().parents[1]


class CostTest(unittest.TestCase):
    def test_free_tier_is_zero(self):
        self.assertEqual(free_tier_actual_cost_brl(), 0.0)

    def test_hypothetical_scales_with_tokens(self):
        cheap = hypothetical_cost_brl(1000, 500)
        dear = hypothetical_cost_brl(100_000, 50_000)
        self.assertGreater(dear, cheap)
        self.assertGreater(cheap, 0.0)


class StatusAndCancelToolsTest(unittest.TestCase):
    def setUp(self):
        self.store = BookingStore(ROOT / "data/agenda.json")
        self.context = {
            "customer_name": "Ana",
            "customer_phone": "+55 12 94444-0001",
            "pending_request_id": "",
        }
        self.tools = {t.name: t for t in make_agent_tools(self.store, self.context)}

    def test_consultar_solicitacao_uses_context_id(self):
        req = self.store.create_request(
            "Ana", self.context["customer_phone"], "combo", "2026-12-17", "10:30", "diego"
        )
        self.context["pending_request_id"] = req["id"]
        found = self.tools["consultar_solicitacao"].invoke({})
        self.assertEqual(found["id"], req["id"])
        self.assertEqual(found["status"], "pending")

    def test_solicitar_cancelamento_goes_pending_with_policy_note(self):
        req = self.store.create_request(
            "Ana", self.context["customer_phone"], "combo", "2026-12-17", "11:30", "diego"
        )
        self.store.approve(req["id"])
        self.context["pending_request_id"] = req["id"]
        result = self.tools["solicitar_cancelamento"].invoke({})
        self.assertEqual(result["status"], "cancel_pending")
        self.assertIn("politica_cancelamento", result)
        self.assertTrue(result["politica_cancelamento"])


class CancelApprovalFlowTest(unittest.TestCase):
    def test_cancel_approve_frees_slot(self):
        store = BookingStore(ROOT / "data/agenda.json")
        graph = build_graph(store, ROOT / "data/knowledge-base.md")
        phone = "+55 12 95555-0001"
        config = {"configurable": {"thread_id": phone}}
        req = store.create_request(
            "Cliente", phone, "combo", "2026-12-17", "12:00", "diego"
        )
        store.approve(req["id"])
        store.request_cancellation(req["id"])
        self.assertEqual(store.get_request(req["id"])["status"], "cancel_pending")

        graph.update_state(
            config,
            {
                "messages": [
                    {"role": "user", "content": "quero cancelar"},
                    {"role": "assistant", "content": "pedi cancelamento"},
                ],
                "customer_name": "Cliente",
                "customer_phone": phone,
                "pending_request_id": req["id"],
                "needs_human": True,
                "intent": "booking",
            },
            as_node="booking",
        )
        paused = graph.invoke(None, config)
        self.assertEqual(
            paused["__interrupt__"][0].value["tipo"], "aprovacao_cancelamento"
        )
        final = graph.invoke(Command(resume="aprovado"), config)
        self.assertEqual(store.get_request(req["id"])["status"], "cancelled")
        starts = {
            slot["start"]
            for slot in store.available_slots("2026-12-17", "combo", "diego")
        }
        self.assertIn("12:00", starts)
        self.assertIn("liberado", final["messages"][-1]["content"].lower())

    def test_cancel_reject_keeps_confirmed(self):
        store = BookingStore(ROOT / "data/agenda.json")
        graph = build_graph(store, ROOT / "data/knowledge-base.md")
        phone = "+55 12 95555-0002"
        config = {"configurable": {"thread_id": phone}}
        req = store.create_request(
            "Cliente", phone, "combo", "2026-12-17", "12:15", "diego"
        )
        store.approve(req["id"])
        store.request_cancellation(req["id"])
        graph.update_state(
            config,
            {
                "messages": [{"role": "user", "content": "cancelar"}],
                "customer_name": "Cliente",
                "customer_phone": phone,
                "pending_request_id": req["id"],
                "needs_human": True,
            },
            as_node="booking",
        )
        graph.invoke(None, config)
        final = graph.invoke(Command(resume="recusado"), config)
        self.assertEqual(store.get_request(req["id"])["status"], "confirmed")
        self.assertIn("manteve", final["messages"][-1]["content"].lower())


class HandoffTest(unittest.TestCase):
    def test_handoff_stops_automatic_replies(self):
        store = BookingStore(ROOT / "data/agenda.json")
        graph = build_graph(store, ROOT / "data/knowledge-base.md")
        phone = "+55 12 96666-0001"
        config = {"configurable": {"thread_id": phone}}
        first = graph.invoke(
            {
                "messages": [{"role": "user", "content": "Quero falar com uma pessoa"}],
                "customer_name": "Cliente",
                "customer_phone": phone,
            },
            config,
        )
        self.assertTrue(first.get("handed_off"))
        self.assertEqual(first.get("intent"), "handoff")
        self.assertIn("automático", first["messages"][-1]["content"].lower())

        second = graph.invoke(
            {"messages": [{"role": "user", "content": "Quanto custa o combo?"}]},
            config,
        )
        self.assertTrue(second.get("handed_off"))
        self.assertIn("já foi transferida", second["messages"][-1]["content"].lower())

    def test_transferir_tool(self):
        store = BookingStore(ROOT / "data/agenda.json")
        tools = {t.name: t for t in make_agent_tools(store)}
        result = tools["transferir_para_humano"].invoke({"motivo": "reclamação"})
        self.assertTrue(result["handoff"])
        self.assertEqual(result["reason"], "reclamação")


class MemoryTest(unittest.TestCase):
    def test_thread_memory_across_turns(self):
        store = BookingStore(ROOT / "data/agenda.json")
        graph = build_graph(store, ROOT / "data/knowledge-base.md")
        phone = "+55 12 97777-0001"
        config = {"configurable": {"thread_id": phone}}

        graph.invoke(
            {
                "messages": [
                    {"role": "user", "content": "Quanto custa o combo corte e barba?"}
                ],
                "customer_name": "Memória Demo",
                "customer_phone": phone,
            },
            config,
        )
        graph.invoke(
            {"messages": [{"role": "user", "content": "Vocês abrem no domingo?"}]},
            config,
        )
        values = graph.get_state(config).values
        self.assertEqual(values["customer_name"], "Memória Demo")
        self.assertEqual(values["customer_phone"], phone)
        roles = [m["role"] for m in values["messages"]]
        self.assertGreaterEqual(len(values["messages"]), 4)
        self.assertEqual(roles.count("user"), 2)
        self.assertEqual(roles.count("assistant"), 2)

    def test_policy_note_helper(self):
        store = BookingStore(ROOT / "data/agenda.json")
        req = {
            "date": "2099-01-01",
            "start": "10:00",
            "service_id": "combo",
            "professional_id": "diego",
        }
        note = cancellation_policy_note(store, req)
        self.assertIn("2h", note)


if __name__ == "__main__":
    unittest.main()
