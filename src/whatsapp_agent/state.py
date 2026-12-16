"""Graph state shared by every node."""

from __future__ import annotations

import operator
from typing import Annotated, TypedDict


class AgentState(TypedDict, total=False):
    messages: Annotated[list[dict], operator.add]  # histórico acumulado
    customer_name: str
    customer_phone: str
    intent: str  # "question" | "booking" | "handoff"
    sources: list[dict]  # RAG sections used in the last answer
    pending_request_id: str  # booking/cancel waiting for human approval
    needs_human: bool
    handed_off: bool  # automático encerrado; sem reativação nesta conversa
    tool_calls: Annotated[list[dict], operator.add]  # audit log
    input_tokens: Annotated[int, operator.add]
    output_tokens: Annotated[int, operator.add]
    estimated_cost_brl: Annotated[float, operator.add]  # hipotético (tabela paga)
    actual_cost_brl: Annotated[float, operator.add]  # tier gratuito = 0
