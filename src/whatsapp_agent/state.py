"""Graph state shared by every node."""

from __future__ import annotations

from typing import TypedDict


class AgentState(TypedDict, total=False):
    messages: list[dict]          # conversation history (role/content)
    customer_name: str
    customer_phone: str
    intent: str                   # "question" | "booking" | "handoff"
    sources: list[dict]           # RAG sections used in the last answer
    pending_request_id: str       # booking request waiting for human approval
    needs_human: bool
    tool_calls: list[dict]        # audit log: tool, args, result summary
    estimated_cost_brl: float     # accumulated model cost for this conversation
