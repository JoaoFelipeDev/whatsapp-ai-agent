# WhatsApp AI Agent — booking assistant study project

A WhatsApp customer-service and booking agent for a **fictional** local
business (a barbershop), built as the hands-on project of a Generative AI
engineering course. The goal is a portfolio-grade AI engineering case:
LangGraph orchestration, RAG with cited sources, human-in-the-loop approval
and an MCP server — with evaluation numbers, not just a demo.

> Status: **skeleton**. Booking domain logic, agent tools, a keyword-RAG
> baseline, the LangGraph shape and tests are in place. Wiring the LLM,
> embeddings and MCP happens phase by phase (see `docs/architecture.md`).
> All business data is fictional; no real WhatsApp number is involved.

## The idea

Customers ask about services, prices and opening hours, check availability
and request a booking — in Portuguese, the way they already talk to local
businesses. The agent answers from a knowledge base **citing its source**,
calls tools to check the agenda, and creates a *pending* booking request.

**The agent never confirms a booking on its own.** Confirmation, rejection
and cancellation are human-only actions, deliberately not exposed as agent
tools. Out-of-scope conversations hand off to a person.

## Run it (no API key needed)

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
PYTHONPATH=src python -m whatsapp_agent.channel --demo
```

## Layout

```
src/whatsapp_agent/
  booking.py   agenda + requests; human-only approve/reject/cancel
  tools.py     the only tools the agent may call
  rag.py       keyword baseline (embeddings land in Phase 2)
  graph.py     LangGraph skeleton: route -> question | booking | handoff
  state.py     graph state, incl. tool-call audit log and cost tracking
  channel.py   simulated channel; real WhatsApp plugs in behind it later
data/          fictional agenda + knowledge base
docs/          architecture decisions and evaluation questions
tests/         domain and RAG-baseline tests
```

## Roadmap

- [ ] Phase 1: LLM with tool calling in the graph, memory per customer,
      human approval via `interrupt()`, cost per conversation
- [ ] Phase 2: embeddings + vector RAG, evaluation before/after
- [ ] Phase 3: MCP server for agenda/approval tools
- [ ] Phase 4: provider comparison (cost, latency, quality in Portuguese)
- [ ] Phase 5: voice messages (transcription), if it earns its place
