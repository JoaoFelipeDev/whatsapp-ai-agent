# Template — start a new project from this base

This repository is a **study skeleton** for a booking-style WhatsApp agent (fictional business + simulator). Use it when you want the same control plane — LangGraph, human approval, RAG with citations, cost tracking, and evaluation — for another domain.

## Keep (platform)

| Piece | Why |
| --- | --- |
| LangGraph router + thread memory (`thread_id`) | Per-conversation state without rewriting the graph |
| Human approval via `interrupt()` / `Command(resume=…)` | Agent never self-confirms sensitive actions |
| Tool boundary | Domain tools for the agent; approve/reject **not** exposed to the agent |
| RAG + `[fonte: …]` citations + abstain below score | Answers grounded in a knowledge base |
| Cost / usage in graph state | Free-tier discipline and hypothetical paid estimates |
| Evaluation scripts + deterministic classifiers | Measurable before/after (RAG, providers) |
| Local MCP (stdio) for operators | Human-side list/approve/reject without HTTP auth theater |
| Configurable LLM providers | Swap Gemini / Groq / OpenRouter via `.env` only |

## Replace (domain)

| Piece | What to change |
| --- | --- |
| Knowledge base | `data/knowledge-base.md` (prices, hours, policies) |
| Agenda seed | `data/agenda.json` (slots, staff, services) |
| Domain tools | `agent_tools.py` / `tools.py` / `booking.py` rules for *your* services |
| Approval rules | What triggers `interrupt()` (book, cancel, refund, …) |
| System prompts | Booking / RAG prompts in `graph.py` (tone, language, guardrails) |
| Provider / model | `LLM_PROVIDER`, `LLM_MODEL`, `GROQ_*`, `OPENROUTER_*` in `.env` |
| Evaluation sets | `docs/evaluation-questions.md` and the 10-task provider battery labels |
| Branding copy | README demo lines, business name, example phone numbers |

Do **not** present a fork as a live client deployment until the channel, persistence, and approval ops are real.

## Minimum steps

1. **Clone and install** (Python ≥ 3.11):

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\pip.exe install -e .
   copy .env.example .env
   ```

2. **Put a free API key** in `.env` (`GOOGLE_API_KEY` and/or `GROQ_API_KEY`). Keep `LLM_MONTHLY_BUDGET_BRL=0` until you knowingly leave free tier.

3. **Swap the domain files**: rewrite `data/knowledge-base.md` and `data/agenda.json` for the new business. Delete or ignore barbershop-specific examples.

4. **Adjust tools and approval**: keep the “pending → human confirms” pattern; change only the domain arguments and validation.

5. **Rewrite the eval questions** so metrics mean something for the new domain. Run:

   ```powershell
   $env:PYTHONPATH="src"
   .\.venv\Scripts\python.exe -m unittest discover -s tests -v
   .\.venv\Scripts\python.exe scripts\evaluate_rag.py --mode vector --write-md
   ```

6. **Smoke the agent** with the simulator (`scripts/demo_fase1.py` or your own script). Confirm: citations present, pending requests created, approve/reject only via interrupt or MCP.

7. **Document honesty**: study vs production, simulator vs WhatsApp, in-memory vs durable store — same bar this repo uses in the README.

## Optional later

- Shared durable store between agent and MCP
- Real WhatsApp channel adapter behind the existing channel interface
- Voice (Phase 5 in the original roadmap)
- Provider re-benchmark after you change tools or prompts
