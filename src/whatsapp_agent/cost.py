"""Estimativa de custo por conversa (nível gratuito = R$ 0).

Tabela hipotética usada para o modelo padrão gemini-3.8-flash (preço pago
publicado pela Google, convertido a BRL com câmbio ilustrativo). O tier
gratuito do AI Studio não cobra — `actual_cost_brl` permanece 0.
"""

from __future__ import annotations

from typing import Any

# USD / 1M tokens (Gemini 3.8 Flash, faixa paga de referência do curso).
INPUT_USD_PER_1M = 0.75
OUTPUT_USD_PER_1M = 3.75
# Câmbio ilustrativo só para relatório didático — não é cotação ao vivo.
DEFAULT_USD_TO_BRL = 5.50


def usage_from_message(message: Any) -> tuple[int, int]:
    """Extrai (input_tokens, output_tokens) de um AIMessage."""
    meta = getattr(message, "usage_metadata", None) or {}
    if isinstance(meta, dict):
        inp = meta.get("input_tokens") or meta.get("prompt_tokens") or 0
        out = meta.get("output_tokens") or meta.get("completion_tokens") or 0
        return int(inp), int(out)
    return 0, 0


def hypothetical_cost_brl(
    input_tokens: int,
    output_tokens: int,
    *,
    usd_to_brl: float = DEFAULT_USD_TO_BRL,
) -> float:
    """Custo hipotético em BRL se a chamada fosse cobrada na tabela paga."""
    usd = (input_tokens / 1_000_000) * INPUT_USD_PER_1M + (
        output_tokens / 1_000_000
    ) * OUTPUT_USD_PER_1M
    return round(usd * usd_to_brl, 6)


def free_tier_actual_cost_brl() -> float:
    return 0.0
