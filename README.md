# WhatsApp AI Agent — booking assistant study project

Agente de atendimento e agendamento via WhatsApp para um negócio **fictício**
(Barbearia Navalha & Cia), feito como projeto de estudos de um curso de
Engenharia de IA Generativa. Desenvolvido contra **simulador** — sem número
real de WhatsApp.

> Status: **Fase 2 pronta.** LLM Gemini Flash-Lite + tools + aprovação humana
> + RAG vetorial local com avaliação before/after. MCP e comparação de
> provedores vêm depois (`docs/architecture.md`).

## O que o agente faz

- Responde dúvidas de preço/política a partir da base, **citando a fonte**
  (RAG vetorial padrão; keyword ainda disponível via `RAG_MODE=keyword`).
- Consulta horários, cria solicitação **pendente**, consulta status, pede
  cancelamento e transfere para humano.
- A equipe aprova/recusa com `interrupt()` / `Command(resume=...)`.
- Nunca confirma agendamento sozinho.

## RAG — antes vs depois

Avaliação automática das 20 perguntas de `docs/evaluation-questions.md`
(termos esperados, sem LLM juiz). Detalhe: [`docs/rag-evaluation.md`](docs/rag-evaluation.md).

| Métrica | Antes (palavra-chave) | Depois (vetorial) |
| --- | --- | --- |
| Acertos | 3 | **14** |
| Erros | 13 | 2 |
| Invenções | 0 | 0 |
| N/A (tool) | 4 | 4 |

Ajuste único: subchunks em Agendamento + “nunca deve fazer” (além da FAQ).

## Como rodar

```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -e .
# .env: GOOGLE_API_KEY + LLM_MODEL=gemini-3.5-flash-lite

$env:PYTHONPATH="src"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v

# avaliação RAG (keyword não gasta embedding; vector indexa 1x e reusa .cache/)
.\.venv\Scripts\python.exe scripts\evaluate_rag.py --mode keyword --write-md
.\.venv\Scripts\python.exe scripts\evaluate_rag.py --mode vector --write-md

.\.venv\Scripts\python.exe scripts\demo_fase1.py
```

## Layout

```
src/whatsapp_agent/
  rag.py          keyword baseline + answer_question()
  vector_rag.py   chunks, embeddings em cache, busca por cosseno
  graph.py        LangGraph (question usa RAG_MODE)
  cost.py         custo real R$ 0 + hipotético Flash-Lite
  …
scripts/evaluate_rag.py
docs/rag-evaluation.md
.cache/           vetores locais (gitignored)
```

## Limitações conhecidas

- Checkpointer em memória; router por palavra-chave.
- Sem WhatsApp real; sem faturamento.
- Q18/Q20 ainda falham no classificador extrativo (desconto/tatuagem).

Decisões: [`docs/decisions.md`](docs/decisions.md).

## Roadmap

- [x] Phase 1: LLM + tools + memória + `interrupt()` + custo
- [x] Phase 2: embeddings + vector RAG + avaliação before/after
- [ ] Phase 3: MCP server para agenda/aprovação
- [ ] Phase 4: comparação de provedores
- [ ] Phase 5: voz (opcional)
