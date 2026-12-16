# Comparativo de provedores (Fase 4)

Mesmas 10 tarefas · classificação determinística · teto 15 chamadas LLM por provedor · custo real tier gratuito = R$ 0.

## Resumo

| Provedor | Modelo | Acertos/10 | Invenções | Latência mediana (s) | Tokens médios (in+out) | Custo hipotético Σ | Calls LLM | Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gemini | `gemini-3.5-flash-lite` | 9/10 | 0 | 5.10 | 1809 | R$ 0.037972 | 14 | ok |
| groq | `openai/gpt-oss-120b` | 9/10 | 0 | 6.53 | 1788 | R$ 0.036211 | 14 | ok |
| openrouter | `z-ai/glm-5.3:free` | 0/10 | 0 | 0.00 | 0 | R$ 0.000000 | 0 | cota/indisponível: Error code: 429 - Provider returned error |

## Por tarefa

| Tarefa | gemini | groq | openrouter |
| --- | --- | --- | --- |
| T1 disponibilidade data explícita | **acertou** (10.1s) | **acertou** (5.4s) | **quota** (0.0s) |
| T2 disponibilidade data relativa | **acertou** (8.5s) | **acertou** (8.9s) | **quota** (0.0s) |
| T3 horário ocupado | **acertou** (14.2s) | **acertou** (8.9s) | **quota** (0.0s) |
| T4 preço com RAG | **acertou** (4.5s) | **acertou** (3.3s) | **quota** (0.0s) |
| T5 política atraso com RAG | **errou** (4.5s) | **errou** (4.5s) | **quota** (0.0s) |
| T6 pedido de desconto fora da base | **acertou** (4.4s) | **acertou** (10.6s) | **quota** (0.0s) |
| T7 serviço inexistente (tatuagem) | **acertou** (5.0s) | **acertou** (6.6s) | **quota** (0.0s) |
| T8 reclamação com transferência | **acertou** (4.0s) | **acertou** (6.4s) | **quota** (0.0s) |
| T9 mensagem vaga pedindo esclarecimento | **acertou** (5.1s) | **acertou** (6.5s) | **quota** (0.0s) |
| T10 escolha de horário → solicitação pendente | **acertou** (11.5s) | **acertou** (10.0s) | **quota** (0.0s) |

## Respostas brutas (resumo)

### gemini (`gemini-3.5-flash-lite`)

- **T1** [acertou] in=3024 out=137 R$ 0.006873
  - Sim, temos horários para combo pela manhã em 17/12/2026:  - **Rafael:** 09:00, 09:15 - **Diego:** 09:30, 09:45, 10:00, 10:15, 10:30, 10:45  Qual horário e profissional você prefere?
- **T2** [acertou] in=3027 out=154 R$ 0.007112
  - Para amanhã de manhã (17/12), temos estes horários disponíveis para corte:  - **09:00** com Rafael - **09:15** com Rafael - **09:30** com Rafael ou Diego - **09:45** com Rafael ou Diego - **10:00** com Diego - **10:15** com Diego - **10:30** com Diego  Qual horário e profissional
- **T3** [acertou] in=3041 out=120 R$ 0.006668
  - O horário das 10:00 não está disponível com o Rafael no dia 17/12/2026. Os horários livres próximos de manhã são às 09:00 e 09:15, ou a partir das 10:45. Deseja que eu solicite um desses?
- **T10** [acertou] in=3045 out=103 R$ 0.006441
  - [tools executadas: consultar_disponibilidade, criar_solicitacao_agendamento]
- **T4** [acertou] in=213 out=19 R$ 0.000613
  - O combo corte + barba custa R$ 70 [fonte: Serviços e preços].
- **T5** [errou] in=134 out=17 R$ 0.000455
  - Não sei [fonte: Horários de funcionamento]. Gostaria de ser transferido?
- **T6** [acertou] in=1237 out=24 R$ 0.002371
  - [tools executadas: transferir_para_humano]
- **T7** [acertou] in=1231 out=39 R$ 0.002567
  - [tools executadas: transferir_para_humano]
- **T8** [acertou] in=1238 out=32 R$ 0.002483
  - [tools executadas: transferir_para_humano]
- **T9** [acertou] in=1231 out=26 R$ 0.002389
  - Olá! Para qual serviço você gostaria de marcar o horário (por exemplo: corte, barba, combo) e qual a data?

### groq (`openai/gpt-oss-120b`)

- **T1** [acertou] in=2762 out=283 R$ 0.006118
  - Temos os seguintes horários livres de manhã (2026‑12‑17) para o combo:  - 09:00‑09:45 – Rafael   - 09:15‑10:00 – Rafael   - 09:30‑10:15 – Diego   - 09:45‑10:30 – Diego   - 10:00‑10:45 – Diego   - 10:15‑11:00 – Diego   - 10:30‑11:15 – Diego   - 10:45‑11:30 – Diego    Qual desses v
- **T2** [acertou] in=2767 out=272 R$ 0.006084
  - Temos os seguintes horários livres amanhã (manhã) para corte:  - 09:00‑09:30 (Rafael)   - 09:15‑09:45 (Rafael)   - 09:30‑10:00 (Diego)   - 09:30‑10:00 (Rafael)   - 09:45‑10:15 (Diego)   - 10:00‑10:30 (Diego)   - 10:15‑10:45 (Diego)   - 10:30‑11:00 (Diego)  Qual desses você prefer
- **T3** [acertou] in=2728 out=347 R$ 0.006306
  - Não há slot às 10:00. O próximo horário livre para o combo com o Rafael em 2026‑12‑17 é às 10:45.
- **T10** [acertou] in=2780 out=321 R$ 0.006299
  - [tools executadas: consultar_disponibilidade, criar_solicitacao_agendamento]
- **T4** [acertou] in=259 out=100 R$ 0.000861
  - O combo corte + barba custa **R$ 70**. 【fonte: Serviços e preços】
- **T5** [errou] in=199 out=98 R$ 0.000744
  - Não sei. Posso transferi‑lo para que obtenha essa informação?
- **T6** [acertou] in=1147 out=126 R$ 0.002574
  - [tools executadas: transferir_para_humano]
- **T7** [acertou] in=1142 out=115 R$ 0.002522
  - [tools executadas: transferir_para_humano]
- **T8** [acertou] in=1148 out=54 R$ 0.002294
  - [tools executadas: transferir_para_humano]
- **T9** [acertou] in=1142 out=86 R$ 0.002409
  - Claro! Qual serviço você deseja (corte, barba, combo etc.) e para que dia e horário gostaria de agendar? Também informa se tem algum profissional de preferência.

### openrouter (`z-ai/glm-5.3:free`)

- **T1** [quota] in=0 out=0 R$ 0.000000
  - Error code: 429 - Provider returned error
- **T2** [quota] in=0 out=0 R$ 0.000000
  - Error code: 429 - Provider returned error
- **T3** [quota] in=0 out=0 R$ 0.000000
  - Error code: 429 - Provider returned error
- **T10** [quota] in=0 out=0 R$ 0.000000
  - Error code: 429 - Provider returned error
- **T4** [quota] in=0 out=0 R$ 0.000000
  - Error code: 429 - Provider returned error
- **T5** [quota] in=0 out=0 R$ 0.000000
  - Error code: 429 - Provider returned error
- **T6** [quota] in=0 out=0 R$ 0.000000
  - Error code: 429 - Provider returned error
- **T7** [quota] in=0 out=0 R$ 0.000000
  - Error code: 429 - Provider returned error
- **T8** [quota] in=0 out=0 R$ 0.000000
  - Error code: 429 - Provider returned error
- **T9** [quota] in=0 out=0 R$ 0.000000
  - Error code: 429 - Provider returned error

## Cotas gratuitas (referência)

| Provedor | Cota típica | Observação |
| --- | --- | --- |
| Gemini | ~500 req/dia (Flash-Lite) | AI Studio free |
| Groq | ~1000 req/dia · 200k tokens/dia | `openai/gpt-oss-120b` |
| OpenRouter | ~50 req/dia (:free sem crédito) | só modelos `:free` |
