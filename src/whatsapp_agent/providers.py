"""Provedores de LLM selecionáveis por configuração (Fase 4).

gemini | groq | openrouter — mesmo agente, só muda cliente/chave/modelo.
Groq e OpenRouter usam ChatOpenAI com base_url (API compatível OpenAI).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Literal

from dotenv import load_dotenv

ProviderName = Literal["gemini", "groq", "openrouter"]

DEFAULT_PROVIDER: ProviderName = "gemini"
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"
# :free + tools + resposta em texto (não use scaledown/toolcall — só emite tool calls).
DEFAULT_OPENROUTER_MODEL = "z-ai/glm-5.3:free"

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

LLM_TIMEOUT_SECONDS = 30.0
LLM_MAX_RETRIES = 2


@dataclass(frozen=True)
class ProviderConfig:
    name: ProviderName
    model: str
    api_key: str
    available: bool
    skip_reason: str = ""


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


def resolve_provider(name: str | None = None) -> ProviderConfig:
    """Resolve provedor a partir de LLM_PROVIDER / nome explícito."""
    load_dotenv()
    raw = (name or _env("LLM_PROVIDER", DEFAULT_PROVIDER)).lower()
    if raw not in {"gemini", "groq", "openrouter"}:
        return ProviderConfig(
            name="gemini",
            model=DEFAULT_GEMINI_MODEL,
            api_key="",
            available=False,
            skip_reason=f"provedor desconhecido: {raw!r} (use gemini|groq|openrouter)",
        )

    if raw == "gemini":
        key = _env("GOOGLE_API_KEY")
        model = _env("LLM_MODEL", DEFAULT_GEMINI_MODEL) or DEFAULT_GEMINI_MODEL
        if not key:
            return ProviderConfig(
                raw, model, "", False, "GOOGLE_API_KEY ausente — pulando Gemini"
            )
        return ProviderConfig(raw, model, key, True)

    if raw == "groq":
        key = _env("GROQ_API_KEY")
        model = _env("GROQ_MODEL", DEFAULT_GROQ_MODEL) or DEFAULT_GROQ_MODEL
        if not key:
            return ProviderConfig(
                raw, model, "", False, "GROQ_API_KEY ausente — pulando Groq"
            )
        return ProviderConfig(raw, model, key, True)

    key = _env("OPENROUTER_API_KEY")
    model = _env("OPENROUTER_MODEL", DEFAULT_OPENROUTER_MODEL) or DEFAULT_OPENROUTER_MODEL
    if not key:
        return ProviderConfig(
            raw, model, "", False, "OPENROUTER_API_KEY ausente — pulando OpenRouter"
        )
    return ProviderConfig(raw, model, key, True)


def list_provider_configs() -> list[ProviderConfig]:
    return [resolve_provider(name) for name in ("gemini", "groq", "openrouter")]


def make_chat_model(
    provider: str | ProviderConfig | None = None,
    *,
    temperature: float | None = None,
) -> Any:
    """Instancia o chat model do provedor (já com timeout/retries baixos)."""
    cfg = provider if isinstance(provider, ProviderConfig) else resolve_provider(provider)
    if not cfg.available:
        raise RuntimeError(cfg.skip_reason or f"provedor {cfg.name} indisponível")

    kwargs: dict[str, Any] = {
        "timeout": LLM_TIMEOUT_SECONDS,
        "max_retries": LLM_MAX_RETRIES,
    }
    # Gemini 3.x Flash ignora temperature em alguns builds — só passa se pedido.
    if temperature is not None:
        kwargs["temperature"] = temperature

    if cfg.name == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model=cfg.model,
            google_api_key=cfg.api_key,
            **kwargs,
        )

    from langchain_openai import ChatOpenAI

    if cfg.name == "groq":
        return ChatOpenAI(
            model=cfg.model,
            api_key=cfg.api_key,
            base_url=GROQ_BASE_URL,
            **kwargs,
        )

    return ChatOpenAI(
        model=cfg.model,
        api_key=cfg.api_key,
        base_url=OPENROUTER_BASE_URL,
        default_headers={
            "HTTP-Referer": "https://github.com/local/whatsapp-ai-agent",
            "X-Title": "whatsapp-ai-agent-study",
        },
        **kwargs,
    )
