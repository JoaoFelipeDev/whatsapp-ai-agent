import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from whatsapp_agent.booking import BookingStore
from whatsapp_agent.rag import load_sections, search
from whatsapp_agent.tools import make_tools

ROOT = Path(__file__).resolve().parents[1]


class BookingTest(unittest.TestCase):
    def setUp(self):
        self.store = BookingStore(ROOT / "data/agenda.json")

    def test_occupied_slot_is_not_offered(self):
        # Rafael is busy 10:00-10:45 on 2026-12-17 (combo).
        slots = self.store.available_slots("2026-12-17", "combo", "rafael")
        starts = {slot["start"] for slot in slots}
        self.assertNotIn("10:00", starts)
        self.assertNotIn("10:15", starts)
        self.assertIn("09:00", starts)

    def test_only_rafael_does_pigmentation(self):
        slots = self.store.available_slots("2026-12-17", "pigmentacao")
        self.assertTrue(slots)
        self.assertEqual({slot["professional_id"] for slot in slots}, {"rafael"})

    def test_closed_on_sunday(self):
        self.assertEqual(self.store.available_slots("2026-12-20", "corte"), [])

    def test_request_is_pending_and_holds_the_slot(self):
        request = self.store.create_request(
            "Cliente Demo", "+55 12 90000-0000", "corte", "2026-12-17", "09:30", "diego"
        )
        self.assertEqual(request["status"], "pending")
        starts = {
            slot["start"]
            for slot in self.store.available_slots("2026-12-17", "corte", "diego")
        }
        self.assertNotIn("09:30", starts)

    def test_only_human_approves_and_cancels(self):
        tools = make_tools(self.store)
        self.assertNotIn("aprovar", " ".join(tools))
        request = self.store.create_request(
            "Cliente Demo", "+55 12 90000-0000", "barba", "2026-12-17", "11:00", "diego"
        )
        self.store.approve(request["id"])
        self.assertEqual(self.store.get_request(request["id"])["status"], "confirmed")
        self.store.request_cancellation(request["id"])
        self.assertEqual(self.store.get_request(request["id"])["status"], "cancel_pending")
        self.store.approve(request["id"])
        self.assertEqual(self.store.get_request(request["id"])["status"], "cancelled")

    def test_unavailable_slot_is_rejected(self):
        with self.assertRaises(ValueError):
            self.store.create_request(
                "Cliente Demo", "+55 12 90000-0000", "combo", "2026-12-17", "10:00", "rafael"
            )


class RagBaselineTest(unittest.TestCase):
    def test_price_question_finds_services_section(self):
        sections = load_sections(ROOT / "data/knowledge-base.md")
        found = search("quanto custa o combo corte e barba", sections, top_k=1)
        self.assertTrue(found)
        self.assertIn("Serviços", found[0]["title"])


if __name__ == "__main__":
    unittest.main()
