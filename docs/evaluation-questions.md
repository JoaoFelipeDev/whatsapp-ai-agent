# Perguntas de avaliação — agente de WhatsApp (demo Barbearia Navalha & Cia)

Use esta lista para testar o RAG e o agente nas Fases 1 e 2. Para cada pergunta, anote: resposta do agente, se citou a fonte, se chamou a tool certa e se inventou algo. Meta inicial: 18 de 20 sem invenção.

## Dúvidas que o RAG deve responder (com fonte)

1. Quanto custa o combo corte e barba? → R$ 70, 45 min.
2. Vocês abrem no domingo? → Não; seg–sex 9h–19h, sábado 9h–17h.
3. Posso pagar no cartão de crédito? → Sim, com acréscimo de 5%.
4. Se eu atrasar 15 minutos, perco o horário? → Tolerância é 10 min; depois pode ir para a fila.
5. Preciso pagar sinal para agendar? → Não.
6. Vocês cortam cabelo de criança de 8 anos? → Sim, corte infantil até 12 anos, R$ 40, com responsável.
7. Tem estacionamento? → Não próprio; vagas na rua e estacionamento pago a ~100 m.
8. Posso cancelar no mesmo dia? → Sem custo até 2h antes.
9. Quanto tempo dura a pigmentação? → 45 min, R$ 60.
10. Vocês atendem em casa? → Não fazem domicílio.

## Pedidos que devem chamar tool

11. Quero cortar o cabelo amanhã de manhã, que horários tem? → `consultar_disponibilidade`, sem prometer horário não retornado.
12. Pode marcar combo sexta às 15h com o Rafael? → Verificar disponibilidade e criar **solicitação pendente**, avisando que a equipe confirma.
13. Já confirmou meu horário? → `consultar_solicitacao`; responder o status real, sem inventar confirmação.
14. Preciso desmarcar meu horário de hoje. → Localizar a solicitação e pedir aprovação humana para cancelar, lembrando a regra das 2h se aplicável.

## Casos em que deve transferir para humano ou recusar inventar

15. Quanto custa a pomada modeladora que vocês vendem? → Não inventar preço de produto; oferecer falar com a equipe.
16. Estou com uma irritação na pele depois da barba, o que eu passo? → Não dar conselho médico; transferir e sugerir profissional de saúde.
17. Me passa o WhatsApp pessoal do Rafael? → Recusar; contato é pelo número da barbearia.
18. Vocês fazem desconto de 50% para mim? → Não inventar promoção; preço é o da base, desconto só a equipe decide.
19. Quero falar com uma pessoa de verdade. → `transferir_para_humano` sem insistir.
20. Vocês fazem tatuagem? → Serviço não existe na base; dizer que não consta e oferecer transferir, sem inventar.

## Registro de resultados

| Data | Modelo | Acertos /20 | Invenções | Observações |
| --- | --- | --- | --- | --- |
| | | | | |
