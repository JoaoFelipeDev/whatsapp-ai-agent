# WhatsApp AI Agent — booking assistant study project

Agente de atendimento e agendamento via WhatsApp para um negócio **fictício**
(Barbearia Navalha & Cia), feito como projeto de estudos de um curso de
Engenharia de IA Generativa. Desenvolvido contra **simulador** — sem número
real de WhatsApp.

> Status: **Fase 1 pronta.** LLM (Gemini gratuito) com tool calling, memória
> por telefone, aprovação humana via `interrupt()` / `Command(resume=...)`,
> rastreamento de tokens/custo e testes automatizados. RAG vetorial e MCP
> vêm nas fases seguintes (`docs/architecture.md`).

## O que o agente faz

- Responde dúvidas de preço/política a partir da base (`data/knowledge-base.md`),
  citando a seção (RAG por palavra-chave nesta fase).
- Consulta horários livres (`consultar_disponibilidade`), com filtro por
  período e limite de quantidade.
- Cria **solicitação pendente** de agendamento — **nunca confirma sozinho**.
- Consulta status real (`consultar_solicitacao`).
- Pede cancelamento (`solicitar_cancelamento`) → também pendente até a equipe.
- Transfere para humano e **encerra o automático** naquela conversa.
- A equipe aprova/recusa com `interrupt()` + `Command(resume=...)`.

## Como rodar

```powershell
# ambiente (uma vez)
python -m venv .venv
.\.venv\Scripts\pip.exe install -e .
# copie .env.example → .env e cole GOOGLE_API_KEY (AI Studio, gratuita)

# testes (não precisam de chave)
$env:PYTHONPATH="src"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v

# demo scriptada do domínio (sem LLM)
.\.venv\Scripts\python.exe -m whatsapp_agent.channel --demo

# demo completa da Fase 1 (preço → agenda → aprovação → status → cancelamento)
.\.venv\Scripts\python.exe scripts\demo_fase1.py

# smokes
.\.venv\Scripts\python.exe scripts\smoke_test.py
.\.venv\Scripts\python.exe scripts\smoke_test_aprovacao.py
```

## Layout

```
src/whatsapp_agent/
  booking.py      agenda + requests; approve/reject só humanos
  tools.py        funções de domínio permitidas ao agente
  agent_tools.py  wrappers @tool (LangChain)
  rag.py          baseline por palavra-chave
  graph.py        LangGraph: route → question | booking | handoff + interrupt
  state.py        estado, audit log, tokens/custo
  cost.py         custo real (R$ 0) e hipotético
  channel.py      canal simulado
scripts/          smoke tests e demo_fase1.py
data/             agenda + knowledge base fictícias
docs/             arquitetura, decisões, perguntas de avaliação
tests/
```

## Limitações conhecidas (aceitáveis na Fase 1)

- Checkpointer **em memória** (some se o processo reiniciar).
- Router por **palavra-chave**, não classificador LLM.
- RAG por **palavra-chave** até a Fase 2 (embeddings).
- Canal simulado; sem WhatsApp real e sem API paga.

Decisões detalhadas: [`docs/decisions.md`](docs/decisions.md).

## Roadmap

- [x] Phase 1: LLM + tools + memória + `interrupt()` + custo por conversa
- [ ] Phase 2: embeddings + vector RAG, avaliação before/after
- [ ] Phase 3: MCP server para agenda/aprovação
- [ ] Phase 4: comparação de provedores
- [ ] Phase 5: voz (opcional)
