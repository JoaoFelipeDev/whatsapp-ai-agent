"""Estimativa de custo por conversa (nível gratuito = R$ 0 real).

Tabelas pagas de referência por provedor/modelo (hipotético didático).
"""

from __future__ import annotations

from typing import Any

# Câmbio ilustrativo — não é cotação ao vivo.
DEFAULT_USD_TO_BRL = 5.50

# USD / 1M tokens (tabela paga de referência).
# gemini-3.5-flash-lite; openai/gpt-oss-120b (Groq); z-ai/glm-5.3:free (OpenRouter = $0).
RATES_USD_PER_1M: dict[str, tuple[float, float]] = {
    "gemini": (0.30, 2.50),
    "groq": (0.33, 0.71),
    "openrouter": (0.0, 0.0),
}

# Compat: taxas do Gemini (padrão do projeto).
INPUT_USD_PER_1M = RATES_USD_PER_1M["gemini"][0]
OUTPUT_USD_PER_1M = RATES_USD_PER_1M["gemini"][1]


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
    provider: str = "gemini",
    usd_to_brl: float = DEFAULT_USD_TO_BRL,
) -> float:
    """Custo hipotético em BRL se a chamada fosse cobrada na tabela paga."""
    rates = RATES_USD_PER_1M.get(provider, RATES_USD_PER_1M["gemini"])
    inp_rate, out_rate = rates
    usd = (input_tokens / 1_000_000) * inp_rate + (output_tokens / 1_000_000) * out_rate
    return round(usd * usd_to_brl, 6)


def free_tier_actual_cost_brl() -> float:
    return 0.0
