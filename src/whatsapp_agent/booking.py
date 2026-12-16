"""Booking domain logic.

Pure Python, no LLM and no channel dependency, so it can be unit-tested
before any model is wired in. The agent may *request* a booking; only a
human may approve, reject or cancel one. Those human actions live here and
are deliberately NOT exposed as agent tools (see tools.py).
"""

from __future__ import annotations

import json
import uuid
from datetime import date, datetime, time, timedelta
from pathlib import Path

HOLDING_STATUSES = {"pending", "confirmed", "cancel_pending"}


def _minutes(value: str) -> int:
    hour, minute = value.split(":")
    return int(hour) * 60 + int(minute)


def _hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _overlaps(start_a: int, end_a: int, start_b: int, end_b: int) -> bool:
    return start_a < end_b and start_b < end_a


class BookingStore:
    """Agenda + booking requests, backed by JSON files for the study phase."""

    def __init__(self, agenda_path: str | Path, requests_path: str | Path | None = None):
        self.agenda = json.loads(Path(agenda_path).read_text(encoding="utf-8"))
        self.requests_path = Path(requests_path) if requests_path else None
        self.requests: list[dict] = []
        if self.requests_path and self.requests_path.exists():
            self.requests = json.loads(self.requests_path.read_text(encoding="utf-8"))

    # -- persistence -----------------------------------------------------
    def _save(self) -> None:
        if self.requests_path:
            self.requests_path.parent.mkdir(parents=True, exist_ok=True)
            self.requests_path.write_text(
                json.dumps(self.requests, ensure_ascii=False, indent=2), encoding="utf-8"
            )

    # -- agenda ----------------------------------------------------------
    def _business_hours(self, day: date) -> tuple[int, int] | None:
        hours = self.agenda["horario_funcionamento"]
        if day.weekday() == 6:  # Sunday
            return None
        key = "sabado" if day.weekday() == 5 else "segunda_a_sexta"
        slot = hours[key]
        return _minutes(slot["abre"]), _minutes(slot["fecha"])

    def _busy(self, day: str, professional_id: str) -> list[tuple[int, int]]:
        busy = [
            (_minutes(item["inicio"]), _minutes(item["fim"]))
            for item in self.agenda.get("ocupados_exemplo", [])
            if item["data"] == day and item["profissional"] == professional_id
        ]
        busy += [
            (_minutes(req["start"]), _minutes(req["end"]))
            for req in self.requests
            if req["date"] == day
            and req["professional_id"] == professional_id
            and req["status"] in HOLDING_STATUSES
        ]
        return busy

    def available_slots(
        self, day: str, service_id: str, professional_id: str | None = None
    ) -> list[dict]:
        """Free start times for a service on a date (YYYY-MM-DD), 15-min grid."""
        service = self.agenda["servicos"].get(service_id)
        if service is None:
            raise ValueError(f"unknown service: {service_id}")
        parsed = date.fromisoformat(day)
        hours = self._business_hours(parsed)
        if hours is None:
            return []
        opens, closes = hours
        duration = service["duracao_min"]
        # Business rule: long services must start at least 1h before closing.
        latest_start = closes - (60 if duration >= 45 else 30)

        slots = []
        for professional in self.agenda["profissionais"]:
            if professional_id and professional["id"] != professional_id:
                continue
            if service_id not in professional["servicos"]:
                continue
            busy = self._busy(day, professional["id"])
            start = opens
            while start <= latest_start:
                end = start + duration
                if end <= closes and not any(
                    _overlaps(start, end, busy_start, busy_end)
                    for busy_start, busy_end in busy
                ):
                    slots.append(
                        {
                            "date": day,
                            "start": _hhmm(start),
                            "end": _hhmm(end),
                            "professional_id": professional["id"],
                            "professional_name": professional["nome"],
                            "service_id": service_id,
                        }
                    )
                start += 15
        return sorted(slots, key=lambda slot: (slot["start"], slot["professional_id"]))

    # -- requests (agent-facing) -----------------------------------------
    def create_request(
        self,
        customer_name: str,
        customer_phone: str,
        service_id: str,
        day: str,
        start: str,
        professional_id: str,
    ) -> dict:
        """Create a PENDING request. Never confirms: a human approves later."""
        free = self.available_slots(day, service_id, professional_id)
        match = next((slot for slot in free if slot["start"] == start), None)
        if match is None:
            raise ValueError("slot is not available")
        request = {
            "id": f"req-{uuid.uuid4().hex[:8]}",
            "customer_name": customer_name,
            "customer_phone": customer_phone,
            "service_id": service_id,
            "date": day,
            "start": start,
            "end": match["end"],
            "professional_id": professional_id,
            "status": "pending",
            "created_at": datetime.now().isoformat(timespec="seconds"),
        }
        self.requests.append(request)
        self._save()
        return request

    def get_request(self, request_id: str) -> dict | None:
        return next((req for req in self.requests if req["id"] == request_id), None)

    def request_cancellation(self, request_id: str) -> dict:
        """Ask to cancel. The cancellation itself also needs human approval."""
        request = self.get_request(request_id)
        if request is None:
            raise ValueError(f"unknown request: {request_id}")
        if request["status"] not in {"pending", "confirmed"}:
            raise ValueError(f"cannot cancel a request with status {request['status']}")
        request["status"] = "cancel_pending"
        self._save()
        return request

    # -- human-only actions (never agent tools) ---------------------------
    def list_pending(self) -> list[dict]:
        return [req for req in self.requests if req["status"] in {"pending", "cancel_pending"}]

    def approve(self, request_id: str) -> dict:
        request = self.get_request(request_id)
        if request is None:
            raise ValueError(f"unknown request: {request_id}")
        if request["status"] == "pending":
            request["status"] = "confirmed"
        elif request["status"] == "cancel_pending":
            request["status"] = "cancelled"
        else:
            raise ValueError(f"nothing to approve for status {request['status']}")
        self._save()
        return request

    def reject(self, request_id: str) -> dict:
        request = self.get_request(request_id)
        if request is None:
            raise ValueError(f"unknown request: {request_id}")
        if request["status"] == "pending":
            request["status"] = "rejected"
        elif request["status"] == "cancel_pending":
            request["status"] = "confirmed"
        else:
            raise ValueError(f"nothing to reject for status {request['status']}")
        self._save()
        return request
