"""Tools the agent is allowed to call.

Note what is missing on purpose: there is no approve/confirm/cancel tool.
The agent proposes; a human decides. Keep it that way when wiring the LLM.
"""

from __future__ import annotations

from .booking import BookingStore


def make_tools(store: BookingStore) -> dict:
    def consultar_disponibilidade(data: str, servico: str, profissional: str | None = None) -> list[dict]:
        """Lista horários livres (data AAAA-MM-DD) para um serviço."""
        return store.available_slots(data, servico, profissional)

    def criar_solicitacao_agendamento(
        nome_cliente: str, telefone: str, servico: str, data: str, horario: str, profissional: str
    ) -> dict:
        """Cria solicitação PENDENTE de agendamento. Não confirma o horário."""
        return store.create_request(nome_cliente, telefone, servico, data, horario, profissional)

    def consultar_solicitacao(solicitacao_id: str) -> dict | None:
        """Consulta o status real de uma solicitação pelo id."""
        return store.get_request(solicitacao_id)

    def solicitar_cancelamento(solicitacao_id: str) -> dict:
        """Pede o cancelamento; a equipe aprova ou não."""
        return store.request_cancellation(solicitacao_id)

    def transferir_para_humano(motivo: str) -> dict:
        """Encerra o atendimento automático e chama a equipe."""
        return {"handoff": True, "reason": motivo}

    return {
        "consultar_disponibilidade": consultar_disponibilidade,
        "criar_solicitacao_agendamento": criar_solicitacao_agendamento,
        "consultar_solicitacao": consultar_solicitacao,
        "solicitar_cancelamento": solicitar_cancelamento,
        "transferir_para_humano": transferir_para_humano,
    }
