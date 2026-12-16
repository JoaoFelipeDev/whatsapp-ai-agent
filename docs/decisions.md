# Decisões — Fase 1

Registro curto das escolhas feitas ao fechar a Fase 1 do agente
(Barbearia Navalha & Cia, negócio fictício, simulador, Gemini gratuito).

## Timeout e retry do modelo

- `timeout=30s` e `max_retries=2` em `ChatGoogleGenerativeAI`.
- Motivo: o free tier do Gemini às vezes demora minutos ou trava; falhar
  cedo com a mensagem original é melhor do que silêncio.
- Erros de API/tool são impressos no terminal (`[LLM ERRO]` / `[TOOL ERRO]`)
  e **não** são engolidos: a exceção do modelo propaga; erros de tool
  voltam como payload para a LLM e também aparecem no log.

## Custo por conversa

- Estado acumula `input_tokens`, `output_tokens`, `estimated_cost_brl` e
  `actual_cost_brl` a partir de `usage_metadata` das respostas.
- **Custo real (tier gratuito AI Studio): R$ 0.**
- **Custo hipotético:** tabela paga de referência do Gemini 3.8 Flash
  (USD 0,75 / 1M input e USD 3,75 / 1M output) × câmbio ilustrativo 5,50.
  Serve para o relatório do curso, não é cobrança real.
- Código: `src/whatsapp_agent/cost.py`.

## Memória

- Checkpointer `InMemorySaver` com `thread_id` = telefone do cliente.
- `messages` (e tokens/custo/audit) usam reducer de acumulação no estado.
- Limitação aceita: memória some se o processo reiniciar (sem checkpointer
  persistente em disco/Postgres nesta fase).

## Aprovação humana

- Agendamento e cancelamento nascem pendentes (`pending` /
  `cancel_pending`).
- O grafo pausa com `interrupt(resumo)`; a equipe retoma com
  `Command(resume='aprovado'|'recusado')` e só então
  `store.approve` / `store.reject` rodam.
- Aprovar/recusar **não** são tools do agente (regra de negócio em
  `booking.py`, intacta).

## Limitações aceitas (Fase 1)

- Router por palavra-chave (sem classificador LLM).
- RAG por sobreposição de palavras (sem embeddings) — resposta de preço
  cita a seção da base.
- Checkpointer só em memória.
- Canal = simulador; sem número real de WhatsApp.
- Sem faturamento / sem API paga da OpenAI.
