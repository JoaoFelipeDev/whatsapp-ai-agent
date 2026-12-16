"""Wrappers LangChain (@tool) sobre as funções de tools.py.

Aprovar/recusar NÃO são tools — ficam no interrupt() humano do grafo.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from langchain_core.tools import BaseTool, tool

from .booking import BookingStore
from .tools import make_tools

DEFAULT_SLOT_LIMIT = 8

_PERIOD_BOUNDS = {
    "manha": ("00:00", "12:00"),
    "tarde": ("12:00", "18:00"),
    "noite": ("18:00", "24:00"),
}


def _normalize_periodo(periodo: str | None) -> str | None:
    if not periodo:
        return None
    key = (
        periodo.strip()
        .lower()
        .replace("ã", "a")
        .replace("á", "a")
        .replace("é", "e")
    )
    aliases = {
        "manha": "manha",
        "morning": "manha",
        "tarde": "tarde",
        "afternoon": "tarde",
        "noite": "noite",
        "night": "noite",
        "evening": "noite",
    }
    return aliases.get(key)


def filter_slots(
    slots: list[dict],
    periodo: str | None = None,
    limite: int = DEFAULT_SLOT_LIMIT,
) -> list[dict]:
    """Filtra horários por período do dia e aplica teto de quantidade."""
    normalized = _normalize_periodo(periodo)
    filtered = slots
    if normalized:
        start, end = _PERIOD_BOUNDS[normalized]
        filtered = [slot for slot in slots if start <= slot["start"] < end]
    limit = max(1, int(limite))
    return filtered[:limit]


def cancellation_policy_note(
    store: BookingStore, request: dict, *, now: datetime | None = None
) -> str:
    """Informa a regra de cancelamento sem custo (N horas antes), sem mudar booking.py."""
    hours = int(store.agenda.get("regras", {}).get("cancelamento_gratis_ate_horas_antes", 2))
    now = now or datetime.now()
    try:
        appointment = datetime.fromisoformat(f"{request['date']}T{request['start']}:00")
    except ValueError:
        return (
            f"Regra da casa: cancelamento sem custo até {hours}h antes do horário."
        )
    free_until = appointment.timestamp() - hours * 3600
    if now.timestamp() <= free_until:
        return (
            f"Cancelamento sem custo aplicável (mais de {hours}h de antecedência)."
        )
    return (
        f"Atenção: faltam menos de {hours}h para o horário; "
        "a equipe avalia se há custo conforme a política da casa."
    )


def make_agent_tools(
    store: BookingStore, customer_context: dict[str, Any] | None = None
) -> list[BaseTool]:
    """Expõe as tools que o agente pode chamar.

    `customer_context` é preenchido pelo grafo com nome, telefone e id da
    solicitação do estado — tools sensíveis não confiam em dados inventados.
    """
    domain = make_tools(store)
    context = customer_context if customer_context is not None else {}

    @tool
    def consultar_disponibilidade(
        data: str,
        servico: str,
        profissional: str | None = None,
        periodo: str | None = None,
        limite: int = DEFAULT_SLOT_LIMIT,
    ) -> list[dict]:
        """Consulta horários livres na agenda da barbearia.

        Use esta tool sempre que o cliente perguntar se há horário, disponibilidade
        ou vagas. Nunca invente horários: só informe o que esta tool devolver.

        Args:
            data: Data do dia desejado no formato AAAA-MM-DD (ex.: 2026-12-17).
                Converta datas relativas ("amanhã", "quinta") para esta forma
                antes de chamar, usando a data de hoje do prompt de sistema.
            servico: Identificador do serviço (ex.: combo, corte, barba,
                infantil, pigmentacao, sobrancelha, pezinho).
            profissional: Identificador opcional do profissional (ex.: rafael,
                diego). Se omitido, lista horários de todos que fazem o serviço.
            periodo: Opcional — manha, tarde ou noite. Quando o cliente pedir
                "de manhã", "à tarde" etc., passe o período para não listar o dia
                inteiro.
            limite: Quantidade máxima de horários a devolver (padrão 8).

        Returns:
            Lista somente com horários livres (data, início, fim, profissional),
            já filtrada por período (se houver) e limitada em quantidade.
            Lista vazia se não houver vaga ou se a barbearia estiver fechada.
        """
        slots = domain["consultar_disponibilidade"](data, servico, profissional)
        return filter_slots(slots, periodo=periodo, limite=limite)

    @tool
    def criar_solicitacao_agendamento(
        servico: str, data: str, horario: str, profissional: str
    ) -> dict:
        """Cria uma solicitação PENDENTE de agendamento. Nunca confirma o horário.

        O status nasce como pendente: só a equipe humana aprova ou recusa depois.
        Nome e telefone do cliente NÃO devem ser inventados — o sistema injeta
        esses dados a partir do estado da conversa.

        Args:
            servico: Identificador do serviço (ex.: combo, corte, barba).
            data: Data no formato AAAA-MM-DD.
            horario: Horário de início no formato HH:MM, já verificado como livre.
            profissional: Identificador do profissional (ex.: rafael, diego).

        Returns:
            Dados da solicitação pendente (inclui id e status 'pending').
        """
        nome = (context.get("customer_name") or "").strip() or "Cliente"
        telefone = (context.get("customer_phone") or "").strip() or "não informado"
        return domain["criar_solicitacao_agendamento"](
            nome, telefone, servico, data, horario, profissional
        )

    @tool
    def consultar_solicitacao(solicitacao_id: str | None = None) -> dict:
        """Consulta o status real de uma solicitação no sistema.

        Nunca invente confirmação: responda só o que esta tool devolver.
        Se o cliente não passar o id, use a solicitação da conversa atual.

        Args:
            solicitacao_id: Id da solicitação (ex.: req-abcd1234). Opcional se
                já houver solicitação no estado da conversa.

        Returns:
            Dados e status reais (pending, confirmed, rejected, cancel_pending,
            cancelled) ou erro se não houver id / solicitação.
        """
        sid = (solicitacao_id or context.get("pending_request_id") or "").strip()
        if not sid:
            return {
                "error": "nenhuma solicitação no contexto; peça o id ao cliente "
                "ou crie uma solicitação antes"
            }
        found = domain["consultar_solicitacao"](sid)
        if found is None:
            return {"error": f"solicitação não encontrada: {sid}"}
        return found

    @tool
    def solicitar_cancelamento(solicitacao_id: str | None = None) -> dict:
        """Pede cancelamento: nasce como cancel_pending; NÃO cancela sozinho.

        A equipe humana aprova ou recusa depois via interrupt(). Informe ao
        cliente a regra de cancelamento sem custo até 2h antes, quando couber.
        Se o id não for passado, usa a solicitação do estado da conversa.

        Args:
            solicitacao_id: Id da solicitação a cancelar. Opcional se já estiver
                no estado.

        Returns:
            Solicitação com status cancel_pending, mais nota da política de 2h.
        """
        sid = (solicitacao_id or context.get("pending_request_id") or "").strip()
        if not sid:
            return {"error": "nenhuma solicitação no contexto para cancelar"}
        updated = domain["solicitar_cancelamento"](sid)
        note = cancellation_policy_note(store, updated)
        return {**updated, "politica_cancelamento": note}

    @tool
    def transferir_para_humano(motivo: str) -> dict:
        """Encerra o atendimento automático e chama a equipe humana.

        Use fora do escopo, reclamação, pedido explícito de pessoa, ou quando
        não souber responder sem inventar. Depois desta tool o agente não deve
        continuar o atendimento automático nesta conversa.

        Args:
            motivo: Motivo curto da transferência (ex.: reclamação, fora do escopo).

        Returns:
            Confirmação de handoff com o motivo.
        """
        return domain["transferir_para_humano"](motivo)

    return [
        consultar_disponibilidade,
        criar_solicitacao_agendamento,
        consultar_solicitacao,
        solicitar_cancelamento,
        transferir_para_humano,
    ]
