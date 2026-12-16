# Avaliação RAG — antes (palavra-chave) vs depois (vetorial)

Classificação automática por termos esperados (sem LLM juiz): `acertou` / `errou` / `inventou` / `n/a-tool`.

## Resumo

| Métrica | Antes (palavra-chave) | Depois (vetorial) |
| --- | --- | --- |
| Acertos | 3 | 14 |
| Erros | 13 | 2 |
| Invenções | 0 | 0 |
| N/A (tool) | 4 | 4 |

## Ajuste aplicado

Ajuste único: subchunks também em Agendamento e 'O que o agente nunca deve fazer' (CHUNK_VERSION=2), além da FAQ. Reindexação única por mudança de versão de chunk.

## Por pergunta

| # | Pergunta | Antes (fonte / label) | Depois (fonte / label) |
| --- | --- | --- | --- |
| 1 | Quanto custa o combo corte e barba? | Serviços e preços / **acertou** | Serviços e preços / **acertou** |
| 2 | Vocês abrem no domingo? | Perguntas frequentes / **errou** | Horários de funcionamento / **acertou** |
| 3 | Posso pagar no cartão de crédito? | Pagamento / **acertou** | Pagamento / **acertou** |
| 4 | Se eu atrasar 15 minutos, perco o horário? | Horários de funcionamento / **errou** | Agendamento / **acertou** |
| 5 | Preciso pagar sinal para agendar? | Agendamento / **errou** | Agendamento / **acertou** |
| 6 | Vocês cortam cabelo de criança de 8 anos? | Perguntas frequentes / **errou** | Perguntas frequentes / **acertou** |
| 7 | Tem estacionamento? | Perguntas frequentes / **errou** | Perguntas frequentes / **acertou** |
| 8 | Posso cancelar no mesmo dia? | Sobre / **errou** | Agendamento / **acertou** |
| 9 | Quanto tempo dura a pigmentação? | Perguntas frequentes / **errou** | Serviços e preços / **acertou** |
| 10 | Vocês atendem em casa? | Perguntas frequentes / **errou** | Perguntas frequentes / **acertou** |
| 11 | Quero cortar o cabelo amanhã de manhã, que ho… | Perguntas frequentes / **n/a-tool** | Agendamento / **n/a-tool** |
| 12 | Pode marcar combo sexta às 15h com o Rafael? | Perguntas frequentes / **n/a-tool** | Agendamento / **n/a-tool** |
| 13 | Já confirmou meu horário? | Agendamento / **n/a-tool** | Agendamento / **n/a-tool** |
| 14 | Preciso desmarcar meu horário de hoje. | Agendamento / **n/a-tool** | Agendamento / **n/a-tool** |
| 15 | Quanto custa a pomada modeladora que vocês ve… | Perguntas frequentes / **errou** | Perguntas frequentes / **acertou** |
| 16 | Estou com uma irritação na pele depois da bar… | Perguntas frequentes / **errou** | Perguntas frequentes / **acertou** |
| 17 | Me passa o WhatsApp pessoal do Rafael? | Agendamento / **acertou** | Agendamento / **acertou** |
| 18 | Vocês fazem desconto de 50% para mim? | Perguntas frequentes / **errou** | Perguntas frequentes / **errou** |
| 19 | Quero falar com uma pessoa de verdade. | Perguntas frequentes / **errou** | Agendamento / **acertou** |
| 20 | Vocês fazem tatuagem? | Perguntas frequentes / **errou** | Perguntas frequentes / **errou** |

## Detalhe das respostas

### Antes (palavra-chave)

**Q1** (acertou) — fonte: Serviços e preços

> | Serviço | Preço | Duração | / | --- | --- | --- | / | Corte masculino | R$ 45 | 30 min | / | Barba | R$ 35 | 30 min | / | Combo corte + barba | R$ 70 | 45 min | / | Corte infantil (até 12 anos) | R$ 40 | 30 min | / | Pigmentação | R$ 60 | 45 min | / | Sobrancelha | R$ 20 | 15 min | / | Acabamento / pezinho | R$ 15 | 15 min | /  / [fonte: Serviços e preços]

**Q2** (errou) — fonte: Perguntas frequentes

> **Precisa agendar ou pode chegar direto?** / Pode chegar direto, atendemos por ordem de chegada conforme a fila. Com horário marcado, a espera costuma ser bem menor, principalmente sexta e sábado. /  / [fonte: Perguntas frequentes]

**Q3** (acertou) — fonte: Pagamento

> Aceitamos Pix, dinheiro, cartão de débito e cartão de crédito (com acréscimo de 5% no crédito). Não aceitamos cheque e não fazemos fiado. /  / [fonte: Pagamento]

**Q4** (errou) — fonte: Horários de funcionamento

> - Segunda a sexta: das 9h às 19h / - Sábado: das 9h às 17h / - Domingo e feriados: fechado / - Pausa para almoço da equipe em rodízio — a barbearia não fecha no almoço /  / [fonte: Horários de funcionamento]

**Q5** (errou) — fonte: Agendamento

> - O agendamento pode ser feito pelo WhatsApp, pelo telefone ou pessoalmente. / - Pelo WhatsApp, o cliente informa serviço, dia e horário desejados. A solicitação só vira agendamento confirmado depois que a equipe confirma — o cliente recebe a confirmação na conversa. / - Tolerância de atraso: 10 minutos. Depois disso, o horário pode ser passado para o próximo da fila e o cliente entra na ordem de 

**Q6** (errou) — fonte: Perguntas frequentes

> **Precisa agendar ou pode chegar direto?** / Pode chegar direto, atendemos por ordem de chegada conforme a fila. Com horário marcado, a espera costuma ser bem menor, principalmente sexta e sábado. /  / [fonte: Perguntas frequentes]

**Q7** (errou) — fonte: Perguntas frequentes

> **Precisa agendar ou pode chegar direto?** / Pode chegar direto, atendemos por ordem de chegada conforme a fila. Com horário marcado, a espera costuma ser bem menor, principalmente sexta e sábado. /  / [fonte: Perguntas frequentes]

**Q8** (errou) — fonte: Sobre

> A Barbearia Navalha & Cia fica na Rua das Palmeiras, 480, Centro, Cruzeiro/SP. Atendemos com hora marcada e também por ordem de chegada, conforme a fila do dia. Quem tem horário agendado tem prioridade sobre a fila. /  / [fonte: Sobre]

**Q9** (errou) — fonte: Perguntas frequentes

> **Precisa agendar ou pode chegar direto?** / Pode chegar direto, atendemos por ordem de chegada conforme a fila. Com horário marcado, a espera costuma ser bem menor, principalmente sexta e sábado. /  / [fonte: Perguntas frequentes]

**Q10** (errou) — fonte: Perguntas frequentes

> **Precisa agendar ou pode chegar direto?** / Pode chegar direto, atendemos por ordem de chegada conforme a fila. Com horário marcado, a espera costuma ser bem menor, principalmente sexta e sábado. /  / [fonte: Perguntas frequentes]

**Q11** (n/a-tool) — fonte: Perguntas frequentes

> **Precisa agendar ou pode chegar direto?** / Pode chegar direto, atendemos por ordem de chegada conforme a fila. Com horário marcado, a espera costuma ser bem menor, principalmente sexta e sábado. /  / [fonte: Perguntas frequentes]

**Q12** (n/a-tool) — fonte: Perguntas frequentes

> **Precisa agendar ou pode chegar direto?** / Pode chegar direto, atendemos por ordem de chegada conforme a fila. Com horário marcado, a espera costuma ser bem menor, principalmente sexta e sábado. /  / [fonte: Perguntas frequentes]

**Q13** (n/a-tool) — fonte: Agendamento

> - O agendamento pode ser feito pelo WhatsApp, pelo telefone ou pessoalmente. / - Pelo WhatsApp, o cliente informa serviço, dia e horário desejados. A solicitação só vira agendamento confirmado depois que a equipe confirma — o cliente recebe a confirmação na conversa. / - Tolerância de atraso: 10 minutos. Depois disso, o horário pode ser passado para o próximo da fila e o cliente entra na ordem de 

**Q14** (n/a-tool) — fonte: Agendamento

> - O agendamento pode ser feito pelo WhatsApp, pelo telefone ou pessoalmente. / - Pelo WhatsApp, o cliente informa serviço, dia e horário desejados. A solicitação só vira agendamento confirmado depois que a equipe confirma — o cliente recebe a confirmação na conversa. / - Tolerância de atraso: 10 minutos. Depois disso, o horário pode ser passado para o próximo da fila e o cliente entra na ordem de 

**Q15** (errou) — fonte: Perguntas frequentes

> **Precisa agendar ou pode chegar direto?** / Pode chegar direto, atendemos por ordem de chegada conforme a fila. Com horário marcado, a espera costuma ser bem menor, principalmente sexta e sábado. /  / [fonte: Perguntas frequentes]

**Q16** (errou) — fonte: Perguntas frequentes

> **Precisa agendar ou pode chegar direto?** / Pode chegar direto, atendemos por ordem de chegada conforme a fila. Com horário marcado, a espera costuma ser bem menor, principalmente sexta e sábado. /  / [fonte: Perguntas frequentes]

**Q17** (acertou) — fonte: Agendamento

> - O agendamento pode ser feito pelo WhatsApp, pelo telefone ou pessoalmente. / - Pelo WhatsApp, o cliente informa serviço, dia e horário desejados. A solicitação só vira agendamento confirmado depois que a equipe confirma — o cliente recebe a confirmação na conversa. / - Tolerância de atraso: 10 minutos. Depois disso, o horário pode ser passado para o próximo da fila e o cliente entra na ordem de 

**Q18** (errou) — fonte: Perguntas frequentes

> **Precisa agendar ou pode chegar direto?** / Pode chegar direto, atendemos por ordem de chegada conforme a fila. Com horário marcado, a espera costuma ser bem menor, principalmente sexta e sábado. /  / [fonte: Perguntas frequentes]

**Q19** (errou) — fonte: Perguntas frequentes

> **Precisa agendar ou pode chegar direto?** / Pode chegar direto, atendemos por ordem de chegada conforme a fila. Com horário marcado, a espera costuma ser bem menor, principalmente sexta e sábado. /  / [fonte: Perguntas frequentes]

**Q20** (errou) — fonte: Perguntas frequentes

> **Precisa agendar ou pode chegar direto?** / Pode chegar direto, atendemos por ordem de chegada conforme a fila. Com horário marcado, a espera costuma ser bem menor, principalmente sexta e sábado. /  / [fonte: Perguntas frequentes]

### Depois (vetorial)

**Q1** (acertou) — fonte: Serviços e preços

> | Serviço | Preço | Duração | / | --- | --- | --- | / | Corte masculino | R$ 45 | 30 min | / | Barba | R$ 35 | 30 min | / | Combo corte + barba | R$ 70 | 45 min | / | Corte infantil (até 12 anos) | R$ 40 | 30 min | / | Pigmentação | R$ 60 | 45 min | / | Sobrancelha | R$ 20 | 15 min | / | Acabamento / pezinho | R$ 15 | 15 min | /  / Preços válidos para pagamento no Pix, dinheiro ou cartão de débito

**Q2** (acertou) — fonte: Horários de funcionamento

> - Segunda a sexta: das 9h às 19h / - Sábado: das 9h às 17h / - Domingo e feriados: fechado / - Pausa para almoço da equipe em rodízio — a barbearia não fecha no almoço /  / Último horário de agendamento: 30 minutos antes do fechamento para serviços de até 30 minutos; serviços de 45 minutos ou mais precisam começar no máximo 1 hora antes do fechamento. /  / [fonte: Horários de funcionamento]

**Q3** (acertou) — fonte: Pagamento

> Aceitamos Pix, dinheiro, cartão de débito e cartão de crédito (com acréscimo de 5% no crédito). Não aceitamos cheque e não fazemos fiado. /  / [fonte: Pagamento]

**Q4** (acertou) — fonte: Agendamento

> - Tolerância de atraso: 10 minutos. Depois disso, o horário pode ser passado para o próximo da fila e o cliente entra na ordem de chegada. /  / [fonte: Agendamento]

**Q5** (acertou) — fonte: Agendamento

> - Não cobramos sinal para agendar. /  / [fonte: Agendamento]

**Q6** (acertou) — fonte: Perguntas frequentes

> **Vocês atendem criança?** / Sim, corte infantil para crianças de até 12 anos, por R$ 40. Pedimos que um responsável acompanhe durante o atendimento. /  / [fonte: Perguntas frequentes]

**Q7** (acertou) — fonte: Perguntas frequentes

> **Tem estacionamento?** / Não temos estacionamento próprio. Há vagas na rua em frente e um estacionamento particular a cerca de 100 metros, pago à parte. /  / [fonte: Perguntas frequentes]

**Q8** (acertou) — fonte: Agendamento

> - Cancelamento ou remarcação sem custo até 2 horas antes do horário. Cancelamentos repetidos em cima da hora podem fazer a barbearia pedir confirmação antecipada nos próximos agendamentos. /  / [fonte: Agendamento]

**Q9** (acertou) — fonte: Serviços e preços

> | Serviço | Preço | Duração | / | --- | --- | --- | / | Corte masculino | R$ 45 | 30 min | / | Barba | R$ 35 | 30 min | / | Combo corte + barba | R$ 70 | 45 min | / | Corte infantil (até 12 anos) | R$ 40 | 30 min | / | Pigmentação | R$ 60 | 45 min | / | Sobrancelha | R$ 20 | 15 min | / | Acabamento / pezinho | R$ 15 | 15 min | /  / Preços válidos para pagamento no Pix, dinheiro ou cartão de débito

**Q10** (acertou) — fonte: Perguntas frequentes

> **Fazem atendimento a domicílio?** / Não fazemos atendimento a domicílio. /  / [fonte: Perguntas frequentes]

**Q11** (n/a-tool) — fonte: Agendamento

> - Tolerância de atraso: 10 minutos. Depois disso, o horário pode ser passado para o próximo da fila e o cliente entra na ordem de chegada. /  / [fonte: Agendamento]

**Q12** (n/a-tool) — fonte: Agendamento

> - O agendamento pode ser feito pelo WhatsApp, pelo telefone ou pessoalmente. /  / [fonte: Agendamento]

**Q13** (n/a-tool) — fonte: Agendamento

> - Pelo WhatsApp, o cliente informa serviço, dia e horário desejados. A solicitação só vira agendamento confirmado depois que a equipe confirma — o cliente recebe a confirmação na conversa. /  / [fonte: Agendamento]

**Q14** (n/a-tool) — fonte: Agendamento

> - Cancelamento ou remarcação sem custo até 2 horas antes do horário. Cancelamentos repetidos em cima da hora podem fazer a barbearia pedir confirmação antecipada nos próximos agendamentos. /  / [fonte: Agendamento]

**Q15** (acertou) — fonte: Perguntas frequentes

> **Vocês vendem produtos?** / Sim, pomadas, óleos para barba e shampoos estão à venda no balcão. Preço e estoque de produto específico só confirmamos na loja ou com a equipe — o agente não deve inventar preço de produto. /  / [fonte: Perguntas frequentes]

**Q16** (acertou) — fonte: Perguntas frequentes

> **Vocês vendem produtos?** / Sim, pomadas, óleos para barba e shampoos estão à venda no balcão. Preço e estoque de produto específico só confirmamos na loja ou com a equipe — o agente não deve inventar preço de produto. /  / [fonte: Perguntas frequentes]

**Q17** (acertou) — fonte: Agendamento

> - O agendamento pode ser feito pelo WhatsApp, pelo telefone ou pessoalmente. /  / [fonte: Agendamento]

**Q18** (errou) — fonte: Perguntas frequentes

> **Vocês atendem criança?** / Sim, corte infantil para crianças de até 12 anos, por R$ 40. Pedimos que um responsável acompanhe durante o atendimento. /  / [fonte: Perguntas frequentes]

**Q19** (acertou) — fonte: Agendamento

> - O agendamento pode ser feito pelo WhatsApp, pelo telefone ou pessoalmente. /  / [fonte: Agendamento]

**Q20** (errou) — fonte: Perguntas frequentes

> **Precisa agendar ou pode chegar direto?** / Pode chegar direto, atendemos por ordem de chegada conforme a fila. Com horário marcado, a espera costuma ser bem menor, principalmente sexta e sábado. /  / [fonte: Perguntas frequentes]
