# Decisões — Fase 1 e Fase 2

Registro curto das escolhas do agente (Barbearia Navalha & Cia, negócio
fictício, simulador, Gemini gratuito).

## Timeout e retry do modelo

- `timeout=30s` e `max_retries=2` em `ChatGoogleGenerativeAI`.
- Motivo: o free tier do Gemini às vezes demora minutos ou trava; falhar
  cedo com a mensagem original é melhor do que silêncio.
- Erros de API/tool são impressos no terminal (`[LLM ERRO]` / `[TOOL ERRO]`)
  e **não** são engolidos.

## Modelo de chat e custo

- Modelo padrão: **`gemini-3.5-flash-lite`** (cota gratuita ~500 req/dia).
  Evitar `gemini-3.8-flash` neste projeto (~20 req/dia).
- **Custo real (tier gratuito): R$ 0.**
- **Custo hipotético Flash-Lite:** USD 0,30 / 1M input e USD 2,50 / 1M output
  × câmbio ilustrativo 5,50 (`src/whatsapp_agent/cost.py`).

## Memória e aprovação humana (Fase 1)

- Checkpointer `InMemorySaver` com `thread_id` = telefone.
- Agendamento/cancelamento pendentes → `interrupt()` →
  `Command(resume='aprovado'|'recusado')`.
- Aprovar/recusar **não** são tools do agente.

## RAG vetorial (Fase 2)

| Parâmetro | Valor |
| --- | --- |
| Embedding | `gemini-embedding-001` (`EMBEDDING_MODEL`) |
| Chunking | 1 chunk por seção `##`; FAQ, Agendamento e “nunca deve fazer” em subchunks (perguntas/`-` bullets). `CHUNK_VERSION=2` |
| Índice | Cache local `.cache/kb_vectors_*.json` (gitignored); reindexa só se hash da base ou versão de chunk mudar |
| top-k | `3` (`RAG_TOP_K`) |
| Limiar | similaridade de cosseno ≥ `0.45` (`RAG_MIN_SCORE`); abaixo → abstém e oferece transferir |
| Resposta | só trechos recuperados + `[fonte: título]`; baseline keyword via `RAG_MODE=keyword` |

**Ajuste único após 1ª rodada vetorial:** subchunks também em Agendamento e
“O que o agente nunca deve fazer” (além da FAQ). Efeito: Q4 (atraso/tolerância)
passou a recuperar Agendamento; acertos RAG 12→14; invenções 0.

## Limitações aceitas

- Router por palavra-chave (sem classificador LLM).
- Checkpointer só em memória.
- Canal = simulador; sem WhatsApp real / sem API paga.
- Perguntas 11–14 são de tool — fora do escopo do RAG (`n/a-tool`).
- Q18 (desconto 50%) e Q20 (tatuagem) ainda falham no classificador extrativo
  quando o trecho recuperado não deixa a recusa explícita o bastante.
