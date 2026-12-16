# Architecture

Study project for a WhatsApp booking agent over a **fictional** local business
(Barbearia Navalha & Cia). Built in phases while following a Generative AI
engineering course; each phase replaces one stub with the real thing.

```mermaid
flowchart TD
    C[Customer on WhatsApp] --> CH[Channel adapter<br/>simulator today]
    CH --> G{LangGraph router}
    G -->|question| RAG[RAG over knowledge base<br/>answers cite the source]
    G -->|booking| T[Tools: availability,<br/>create request, status]
    G -->|out of scope| H[Handoff to human]
    T --> P[Pending request]
    P --> A{Human approval}
    A -->|approve| OK[Confirmed booking]
    A -->|reject| NO[Customer informed]
```

## Decisions that matter

- **The agent never confirms a booking.** It creates a *pending* request;
  approval/rejection/cancellation are human-only actions and are not exposed
  as agent tools. This is enforced in code, not just in the prompt.
- **Channel-agnostic core.** Booking logic and the graph know nothing about
  WhatsApp. Development runs against a simulator; a real channel (official
  API, or a dedicated number that can be lost) plugs in later.
- **Prices and policies come from retrieval, not memory.** Answers about the
  business must cite the knowledge-base section they came from.
- **Baseline before embeddings.** `rag.py` starts as keyword search so the
  Phase 2 vector RAG has something measurable to beat on
  `docs/evaluation-questions.md`.
- **Cost is state.** Every conversation accumulates estimated model cost and
  a tool-call audit log in the graph state.

## Roadmap

1. **Phase 1 — Agent:** ~~wire an LLM with tool calling into the LangGraph
   skeleton, memory per customer, human approval via `interrupt()`.~~ **Done**
   (see `docs/decisions.md`). Checkpointer still in-memory by design for now.
2. **Phase 2 — RAG:** ~~embeddings + local vector store + before/after
   evaluation.~~ **Done** (`docs/rag-evaluation.md`, `docs/decisions.md`).
3. **Phase 3 — MCP:** ~~expose availability/pending-requests/approval as a
   local stdio MCP server.~~ **Done** (`mcp_server.py`, `docs/mcp-cursor.example.json`).
4. **Phase 4 — Providers:** ~~same task across providers, cost/latency table.~~
   **Done** (`providers.py`, `scripts/compare_providers.py`,
   `docs/provider-comparison.md`). Groq/OpenRouter pending local API keys.
5. **Phase 5 — Voice (optional):** transcribe customer audio messages.
