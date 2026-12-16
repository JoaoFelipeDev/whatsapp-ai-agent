# WhatsApp AI Agent — study project

A **LangGraph** booking assistant for a **fictional** barbershop (Barbearia Navalha & Cia), built as coursework in Generative AI engineering. Customers talk through a **simulator** — there is no real WhatsApp number and no production client.

The agent answers policy/price questions with **cited RAG**, checks availability with **tools**, and creates **pending** booking requests. A human must approve or reject via LangGraph `interrupt()` (or the local MCP operator tools). The agent **never** confirms a booking on its own.

## Demo (real output)

RAG over the knowledge base (keyword mode, no LLM):

```text
Customer: Quanto custa o combo corte e barba?

Agent:
| Serviço | Preço | Duração |
| --- | --- | --- |
| Corte masculino | R$ 45 | 30 min |
| Barba | R$ 35 | 30 min |
| Combo corte + barba | R$ 70 | 45 min |
...
[fonte: Serviços e preços]
```

Out-of-scope handoff (graph, no LLM):

```text
Customer: Quero falar com uma pessoa
Agent: Vou te transferir para um atendente humano. O atendimento automático foi encerrado nesta conversa.
```

Tool-calling turn from the measured provider battery ([`docs/provider-comparison.md`](docs/provider-comparison.md)):

```text
Customer: Tem horário para combo em 2026-12-17 de manhã?
Agent (Gemini): Sim, temos horários para combo pela manhã em 17/12/2026:
  Rafael: 09:00, 09:15 — Diego: 09:30 …
```

Full scripted walkthrough (RAG → LLM availability → pending → human approve):

```powershell
$env:PYTHONPATH="src"
.\.venv\Scripts\python.exe scripts\demo_fase1.py
```

## Architecture

```mermaid
flowchart TD
    C[Customer message] --> CH[Channel adapter<br/>simulator]
    CH --> G{LangGraph router}
    G -->|question| RAG[RAG + source citation]
    G -->|booking| T[Tools: availability / pending / status]
    G -->|out of scope| H[Handoff to human]
    T --> P[Pending request]
    P --> A{Human approval<br/>interrupt or MCP}
    A -->|approve| OK[Confirmed booking]
    A -->|reject| NO[Customer informed]
```

More detail: [`docs/architecture.md`](docs/architecture.md).

## Measured results

### RAG — keyword vs vector ([`docs/rag-evaluation.md`](docs/rag-evaluation.md))

| Metric | Before (keyword) | After (vector) |
| --- | --- | --- |
| Correct | 3 | **14** |
| Wrong | 13 | 2 |
| Invented | 0 | 0 |
| N/A (tool-only questions) | 4 | 4 |

### Providers — same 10-task battery ([`docs/provider-comparison.md`](docs/provider-comparison.md))

| Provider | Model | Score | Invented | Median latency | Avg tokens (in+out) | Hypothetical cost Σ | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Gemini | `gemini-3.5-flash-lite` | **9/10** | 0 | 5.10 s | 1809 | R$ 0.037972 | default |
| Groq | `openai/gpt-oss-120b` | **9/10** | 0 | 6.53 s | 1788 | R$ 0.036211 | free-tier reserve |
| OpenRouter | `z-ai/glm-5.3:free` | 0/10 | 0 | — | — | — | unavailable (429) in that run |

Real free-tier spend for the battery: **R$ 0**. Hypothetical costs use paid rate cards for teaching only. Shared miss: delay-policy task when keyword RAG retrieved the wrong section (model abstained; did not invent).

## How to run

Requires **Python ≥ 3.11**. Dependencies are declared in [`pyproject.toml`](pyproject.toml) (`langgraph`, `langchain-core`, `langchain-google-genai`, `langchain-openai`, `python-dotenv`, `mcp[cli]`).

```powershell
git clone <this-repo>
cd whatsapp-ai-agent
python -m venv .venv
.\.venv\Scripts\pip.exe install -e .
copy .env.example .env
# Edit .env: set GOOGLE_API_KEY (free AI Studio key). Optional: GROQ_API_KEY / OPENROUTER_API_KEY.

$env:PYTHONPATH="src"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe scripts\demo_fase1.py
```

Useful extras:

```powershell
.\.venv\Scripts\python.exe scripts\evaluate_rag.py --mode vector --write-md
.\.venv\Scripts\python.exe scripts\compare_providers.py
.\.venv\Scripts\python.exe scripts\mcp_list_tools.py
```

Provider switch: `LLM_PROVIDER=gemini|groq|openrouter` in `.env`. Missing keys skip that provider with a clear warning.

Reuse this repo for another domain: [`TEMPLATE.md`](TEMPLATE.md).

## Known limitations

- Study project only — fictional business, **simulator** channel, not a client engagement.
- Checkpointer and MCP operator store are **in-memory** (MCP process ≠ agent process).
- Router is keyword-based (no LLM classifier).
- No real WhatsApp, no paid billing, no shared on-disk agenda between agent and MCP yet.
- Free-tier rate limits apply (e.g. Gemini Flash-Lite ~15 RPM).

Design choices: [`docs/decisions.md`](docs/decisions.md).
