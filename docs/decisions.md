# Decisões — Fase 1–4

Registro curto das escolhas do agente (Barbearia Navalha & Cia, negócio
fictício, simulador, provedores gratuitos).

## Timeout e retry do modelo

- `timeout=30s` e `max_retries=2` em todos os clientes (`providers.py`).
- Motivo: o free tier às vezes demora minutos ou trava; falhar cedo com a
  mensagem original é melhor do que silêncio.
- Erros de API/tool são impressos no terminal (`[LLM ERRO]` / `[TOOL ERRO]`)
  e **não** são engolidos.

## Modelo de chat e custo

- Modelo padrão: **`gemini-3.5-flash-lite`** via `LLM_PROVIDER=gemini`
  (cota ~500 req/dia · **15 RPM** no free tier).
  Evitar `gemini-3.8-flash` neste projeto (~20 req/dia).
- **Custo real (tier gratuito): R$ 0.**
- **Custo hipotético** por provedor em `src/whatsapp_agent/cost.py`
  (Gemini / Groq / OpenRouter `:free` = USD 0).

## Provedores (Fase 4) — recomendação medida

Fonte: `scripts/compare_providers.py` → `docs/provider-comparison.md`
(mesmas 10 tarefas, ≤15 calls/provedor, classificação determinística).

| Provedor | Modelo | Medido nesta sessão |
| --- | --- | --- |
| Gemini | `gemini-3.5-flash-lite` | **9/10** acertos · **0** invenções · lat. mediana 5,93 s · ~1806 tok · Σ hipotético R$ 0,0377 |
| Groq | `openai/gpt-oss-120b` | **não medido** — `GROQ_API_KEY` ausente |
| OpenRouter | `z-ai/glm-5.3:free` | **não medido** — `OPENROUTER_API_KEY` ausente |

**Padrão:** Gemini Flash-Lite (único com números nesta rodada; 0 invenções;
falha restante = T5 atraso com contexto keyword errado, sem inventar preço/política).

**Reserva quando a cota estourar:** `LLM_PROVIDER=groq` + `GROQ_API_KEY`
(`openai/gpt-oss-120b`; não usar `llama-3.3-70b-versatile`). Terciário:
OpenRouter `z-ai/glm-5.3:free` (~50 req/dia sem crédito).

**Critério de troca (só com números):** reexecutar o comparativo com as três
chaves; trocar o padrão se outro provedor tiver ≥ acertos, 0 invenções e
latência mediana menor **ou** se o padrão estiver indisponível por cota/RPM
enquanto a reserva responder.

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

## MCP local (Fase 3)

- SDK **`mcp` 2.x** com `MCPServer` (`from mcp.server import MCPServer`).
  O `FastMCP` da v1 não existe mais neste pacote.
- Transporte **stdio** apenas (sem HTTP, sem auth fingida).
- Ferramentas: disponibilidade, fila pendente, **aprovar/recusar (operador
  humano no Cursor)**, busca vetorial na base.
- Aprovar/recusar no MCP **não** são tools do agente WhatsApp — a fronteira
  da Fase 1 permanece.
- **Estado em memória do processo MCP**, separado do processo do agente.
  O servidor nasce com uma solicitação pendente de exemplo (Cliente Demo).
  Persistência compartilhada agente↔MCP continua **TODO** (fora desta sessão).
- Logs só em **stderr**; stdout é o protocolo.

## Limitações aceitas

- Router por palavra-chave (sem classificador LLM).
- Checkpointer só em memória.
- Canal = simulador; sem WhatsApp real / sem API paga.
- Perguntas 11–14 são de tool — fora do escopo do RAG (`n/a-tool`).
- Q18 (desconto 50%) e Q20 (tatuagem) ainda falham no classificador extrativo
  quando o trecho recuperado não deixa a recusa explícita o bastante.
- MCP e agente não compartilham store em disco nesta fase.
