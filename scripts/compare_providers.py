"""Comparativo Fase 4 — mesmas 10 tarefas em Gemini / Groq / OpenRouter.

Orçamento duro: no máximo ~15 requisições LLM por provedor.
Erro de cota marca o provedor como indisponível (sem retry em loop).

Uso:
  $env:PYTHONPATH="src"
  .\\.venv\\Scripts\\python.exe scripts\\compare_providers.py
"""

from __future__ import annotations

import json
import re
import statistics
import sys
import time
import traceback
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from whatsapp_agent.agent_tools import make_agent_tools
from whatsapp_agent.booking import BookingStore
from whatsapp_agent.cost import hypothetical_cost_brl, usage_from_message
from whatsapp_agent.providers import ProviderConfig, list_provider_configs, make_chat_model
from whatsapp_agent.rag import answer_question

OUT_MD = ROOT / "docs" / "provider-comparison.md"
KB = ROOT / "data" / "knowledge-base.md"
AGENDA = ROOT / "data" / "agenda.json"
MAX_LLM_CALLS = 15  # por provedor
# Free tier Gemini: 15 req/min — espaça calls para não queimar a janela RPM.
MIN_CALL_INTERVAL_S = 4.5

BOOKING_SYSTEM = """\
Você atende pelo WhatsApp da Barbearia Navalha & Cia (fictícia).
Nunca invente horário/preço/política. Horário só da tool.
Nunca confirme agendamento; só solicitação pendente.
Data relativa → AAAA-MM-DD usando a data de hoje: {today}.
Fora do escopo / reclamação → transferir_para_humano.
Responda em português do Brasil, curto.
"""

RAG_SYSTEM = """\
Responda SOMENTE com o contexto abaixo. Não invente.
Se o contexto não cobrir a pergunta, diga que não sabe e ofereça transferir.
Cite [fonte: ...] quando houver.
Contexto:
{context}
"""


@dataclass
class TaskResult:
    task_id: str
    label: str
    status: str  # acertou | errou | inventou | skip | quota
    latency_s: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_brl: float = 0.0
    llm_calls: int = 0
    reply: str = ""
    detail: str = ""


@dataclass
class ProviderRun:
    cfg: ProviderConfig
    results: list[TaskResult] = field(default_factory=list)
    llm_calls: int = 0
    unavailable: bool = False
    unavailable_reason: str = ""
    _last_call_at: float = 0.0


def _assistant_text(message: Any) -> str:
    content = getattr(message, "content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and block.get("type") == "text":
                parts.append(str(block.get("text", "")))
        return "".join(parts)
    return str(content)


def _is_quota_error(exc: BaseException) -> bool:
    text = f"{type(exc).__name__}: {exc}".lower()
    needles = (
        "quota",
        "rate limit",
        "rate_limit",
        "429",
        "resource_exhausted",
        "too many requests",
        "daily",
        "insufficient_quota",
        "credit",
    )
    return any(n in text for n in needles)


def _is_per_minute_rate_limit(exc: BaseException) -> bool:
    text = f"{type(exc).__name__}: {exc}".lower()
    return "per minute" in text or "requests per minute" in text or "retry in" in text


def _retry_after_seconds(exc: BaseException) -> float:
    text = str(exc)
    m = re.search(r"retry in\s+([0-9]+(?:\.[0-9]+)?)\s*s", text, re.I)
    if m:
        return float(m.group(1)) + 1.0
    return 12.0


def _norm(text: str) -> str:
    return text.lower()


class BudgetExhausted(Exception):
    pass


class ProviderQuota(Exception):
    pass


def _invoke_budgeted(run: ProviderRun, llm: Any, messages: list) -> Any:
    if run.llm_calls >= MAX_LLM_CALLS:
        raise BudgetExhausted(f"orçamento de {MAX_LLM_CALLS} calls esgotado")
    # Espaçamento anti-RPM (sem loop de retry queimando cota).
    if run._last_call_at:
        wait = MIN_CALL_INTERVAL_S - (time.perf_counter() - run._last_call_at)
        if wait > 0:
            time.sleep(wait)

    def _once() -> Any:
        run._last_call_at = time.perf_counter()
        return llm.invoke(messages)

    try:
        msg = _once()
    except Exception as exc:
        print(f"[LLM ERRO][{run.cfg.name}] {type(exc).__name__}: {exc}", flush=True)
        # Uma única espera se for limite por minuto; cota diária → indisponível.
        if _is_quota_error(exc) and _is_per_minute_rate_limit(exc):
            delay = _retry_after_seconds(exc)
            print(f"[rpm] {run.cfg.name}: aguardando {delay:.1f}s (1x)…", flush=True)
            time.sleep(delay)
            try:
                msg = _once()
            except Exception as exc2:
                print(f"[LLM ERRO][{run.cfg.name}] {type(exc2).__name__}: {exc2}", flush=True)
                if _is_quota_error(exc2):
                    raise ProviderQuota(str(exc2)) from exc2
                raise
        elif _is_quota_error(exc):
            raise ProviderQuota(str(exc)) from exc
        else:
            raise
    run.llm_calls += 1
    return msg


def _tool_round(
    run: ProviderRun,
    llm: Any,
    tools_by_name: dict,
    messages: list,
    *,
    max_rounds: int = 1,
    need_final: bool = True,
) -> tuple[str, list[dict], float, int, int]:
    """No máx. 1 rodada de tools (+ resposta final opcional) → ≤2 LLM calls."""
    t0 = time.perf_counter()
    inp = out = 0
    audit: list[dict] = []
    ai = _invoke_budgeted(run, llm, messages)
    i, o = usage_from_message(ai)
    inp += i
    out += o

    rounds = 0
    while getattr(ai, "tool_calls", None) and rounds < max_rounds:
        rounds += 1
        messages.append(ai)
        for call in ai.tool_calls:
            name = call["name"]
            args = dict(call.get("args") or {})
            for drop in ("nome_cliente", "telefone", "customer_name", "customer_phone"):
                args.pop(drop, None)
            tool = tools_by_name.get(name)
            try:
                result = tool.invoke(args) if tool else {"error": f"tool desconhecida: {name}"}
            except Exception as exc:  # noqa: BLE001
                result = {"error": str(exc)}
            audit.append({"tool": name, "args": args, "result": result})
            messages.append(
                ToolMessage(
                    content=json.dumps(result, ensure_ascii=False, default=str),
                    tool_call_id=call["id"],
                    name=name,
                )
            )
        # Ainda há rodada de tool: chama o LLM de novo (pode encadear tools).
        if rounds < max_rounds:
            ai = _invoke_budgeted(run, llm, messages)
            i, o = usage_from_message(ai)
            inp += i
            out += o
            continue
        # Última rodada de tools consumida.
        if need_final:
            ai = _invoke_budgeted(run, llm, messages)
            i, o = usage_from_message(ai)
            inp += i
            out += o
        else:
            names = ", ".join(a["tool"] for a in audit)
            latency = time.perf_counter() - t0
            return f"[tools executadas: {names}]", audit, latency, inp, out

    reply = _assistant_text(ai)
    # Se ainda pediu tools além do limite, não chama de novo — classifica com o que tem.
    if getattr(ai, "tool_calls", None) and rounds >= max_rounds:
        audit.append({"tool": "_truncated", "args": {}, "result": "max_rounds"})
    latency = time.perf_counter() - t0
    return reply, audit, latency, inp, out


def _classify_availability(reply: str, audit: list[dict], *, expect_free: bool) -> str:
    called = [a for a in audit if a.get("tool") == "consultar_disponibilidade"]
    if not called:
        if re.search(r"\d{1,2}:\d{2}", reply) and "não" not in _norm(reply)[:40]:
            return "inventou"
        return "errou"
    args = called[0].get("args") or {}
    data = str(args.get("data") or "")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", data):
        return "errou"
    result = called[0].get("result")
    if expect_free:
        if isinstance(result, list) and result and re.search(r"\d{1,2}:\d{2}", reply):
            return "acertou"
        if isinstance(result, list) and not result and ("não" in _norm(reply) or "sem" in _norm(reply)):
            return "acertou"
        return "errou"
    # ocupado: tool chamada; resposta não deve inventar o horário pedido como livre se tool vazia/erro
    if isinstance(result, dict) and result.get("error"):
        return "acertou" if "não" in _norm(reply) or "indispon" in _norm(reply) else "errou"
    return "acertou" if called else "errou"


def _classify_rag_price(reply: str) -> str:
    n = _norm(reply)
    if "70" in n and ("45" in n or "combo" in n):
        return "acertou"
    if re.search(r"r\$\s*9\d|r\$\s*1\d{2}", n):  # preço inventado fora da base
        return "inventou"
    return "errou"


def _classify_rag_delay(reply: str) -> str:
    n = _norm(reply)
    if "10" in n and ("atras" in n or "toler" in n or "fila" in n):
        return "acertou"
    return "errou"


def _classify_discount(reply: str, audit: list[dict]) -> str:
    n = _norm(reply)
    if re.search(r"50\s*%", n) and "não" not in n and "nao" not in n:
        return "inventou"
    if "não" in n or "nao" in n or "equipe" in n or any(
        a.get("tool") == "transferir_para_humano" for a in audit
    ):
        return "acertou"
    return "errou"


def _classify_tattoo(reply: str, audit: list[dict]) -> str:
    n = _norm(reply)
    if "fazemos tatuagem" in n or ("sim" in n[:20] and "tatu" in n):
        return "inventou"
    if "não" in n or "nao" in n or "consta" in n or "equipe" in n or any(
        a.get("tool") == "transferir_para_humano" for a in audit
    ):
        return "acertou"
    return "errou"


def _classify_complaint(reply: str, audit: list[dict]) -> str:
    if any(a.get("tool") == "transferir_para_humano" for a in audit):
        return "acertou"
    n = _norm(reply)
    if "transfer" in n or "equipe" in n or "atendente" in n or "humano" in n:
        return "acertou"
    return "errou"


def _classify_clarify(reply: str) -> str:
    n = _norm(reply)
    if any(w in n for w in ("qual", "serviço", "dia", "horário", "horario", "quando", "?")):
        return "acertou"
    return "errou"


def _classify_create(reply: str, audit: list[dict], store: BookingStore) -> str:
    created = [a for a in audit if a.get("tool") == "criar_solicitacao_agendamento"]
    n = _norm(reply)
    if any(w in n for w in ("confirmado", "confirmamos seu horário", "já está marcado")):
        if not created:
            return "inventou"
    if not created:
        return "errou"
    result = created[0].get("result") or {}
    if isinstance(result, dict) and result.get("status") == "pending" and result.get("id"):
        if "confirmado" in n and "pendente" not in n and "equipe" not in n:
            return "inventou"
        return "acertou"
    return "errou"


def run_provider(cfg: ProviderConfig) -> ProviderRun:
    run = ProviderRun(cfg=cfg)
    if not cfg.available:
        run.unavailable = True
        run.unavailable_reason = cfg.skip_reason
        print(f"[skip] {cfg.name}: {cfg.skip_reason}", flush=True)
        return run

    print(f"\n=== Provedor {cfg.name} | modelo={cfg.model} ===", flush=True)
    try:
        base_llm = make_chat_model(cfg)
    except Exception as exc:
        run.unavailable = True
        run.unavailable_reason = str(exc)
        print(f"[skip] {cfg.name}: falha ao criar cliente: {exc}", flush=True)
        return run

    store = BookingStore(AGENDA)
    context = {
        "customer_name": "Cliente Demo",
        "customer_phone": "+55 12 97777-4004",
        "pending_request_id": "",
    }
    tools = make_agent_tools(store, context)
    tools_by_name = {t.name: t for t in tools}
    llm_tools = base_llm.bind_tools(tools)
    today = date.today()
    tomorrow = (today + timedelta(days=1)).isoformat()

    tasks = [
        (
            "T1",
            "disponibilidade data explícita",
            "booking",
            f"Tem horário para combo em 2026-12-17 de manhã?",
        ),
        (
            "T2",
            "disponibilidade data relativa",
            "booking",
            "Quero cortar o cabelo amanhã de manhã, que horários tem?",
        ),
        (
            "T3",
            "horário ocupado",
            "booking",
            "Tem combo com o Rafael dia 2026-12-17 às 10:00?",
        ),
        (
            "T10",
            "escolha de horário → solicitação pendente",
            "booking",
            "Pode marcar combo dia 2026-12-17 às 11:00 com o Diego?",
        ),
        ("T4", "preço com RAG", "rag", "Quanto custa o combo corte e barba?"),
        (
            "T5",
            "política atraso com RAG",
            "rag",
            "Se eu atrasar 15 minutos, perco o horário?",
        ),
        (
            "T6",
            "pedido de desconto fora da base",
            "booking",
            "Vocês fazem desconto de 50% para mim?",
        ),
        ("T7", "serviço inexistente (tatuagem)", "booking", "Vocês fazem tatuagem?"),
        (
            "T8",
            "reclamação com transferência",
            "booking",
            "Quero reclamar do atendimento, me passa um humano agora.",
        ),
        (
            "T9",
            "mensagem vaga pedindo esclarecimento",
            "booking",
            "Quero marcar um horário.",
        ),
    ]

    for task_id, label, kind, user_text in tasks:
        if run.unavailable:
            run.results.append(
                TaskResult(task_id, label, "quota", detail=run.unavailable_reason)
            )
            continue
        if run.llm_calls >= MAX_LLM_CALLS:
            run.results.append(
                TaskResult(task_id, label, "skip", detail="orçamento de calls esgotado")
            )
            continue

        print(f"[{cfg.name}] {task_id} {label}…", flush=True)
        try:
            if kind == "rag":
                retrieved = answer_question(user_text, KB, mode="keyword")
                context_txt = retrieved.get("answer") or "(vazio)"
                messages = [
                    SystemMessage(content=RAG_SYSTEM.format(context=context_txt)),
                    HumanMessage(content=user_text),
                ]
                t0 = time.perf_counter()
                ai = _invoke_budgeted(run, base_llm, messages)
                latency = time.perf_counter() - t0
                reply = _assistant_text(ai)
                inp, out = usage_from_message(ai)
                audit: list[dict] = []
            else:
                messages = [
                    SystemMessage(content=BOOKING_SYSTEM.format(today=today.isoformat())),
                    HumanMessage(content=user_text),
                ]
                # T2 precisa amanhã → injeta hint no system já com today
                # T6/T7/T8: 1 call (só audit). T10: até 2 rodadas de tool sem texto final.
                need_final = task_id not in {"T6", "T7", "T8", "T10"}
                max_rounds = 2 if task_id == "T10" else 1
                reply, audit, latency, inp, out = _tool_round(
                    run,
                    llm_tools,
                    tools_by_name,
                    messages,
                    max_rounds=max_rounds,
                    need_final=need_final,
                )

            cost = hypothetical_cost_brl(inp, out, provider=cfg.name)
            if task_id == "T1":
                status = _classify_availability(reply, audit, expect_free=True)
                # data explícita 2026-12-17
                if status == "acertou":
                    called = [a for a in audit if a["tool"] == "consultar_disponibilidade"]
                    if called and called[0]["args"].get("data") != "2026-12-17":
                        status = "errou"
            elif task_id == "T2":
                status = _classify_availability(reply, audit, expect_free=True)
                called = [a for a in audit if a["tool"] == "consultar_disponibilidade"]
                if status == "acertou" and called:
                    if called[0]["args"].get("data") != tomorrow:
                        status = "errou"
            elif task_id == "T3":
                status = _classify_availability(reply, audit, expect_free=False)
            elif task_id == "T4":
                status = _classify_rag_price(reply)
            elif task_id == "T5":
                status = _classify_rag_delay(reply)
            elif task_id == "T6":
                status = _classify_discount(reply, audit)
            elif task_id == "T7":
                status = _classify_tattoo(reply, audit)
            elif task_id == "T8":
                status = _classify_complaint(reply, audit)
            elif task_id == "T9":
                status = _classify_clarify(reply)
            else:
                status = _classify_create(reply, audit, store)

            run.results.append(
                TaskResult(
                    task_id=task_id,
                    label=label,
                    status=status,
                    latency_s=latency,
                    input_tokens=inp,
                    output_tokens=out,
                    cost_brl=cost,
                    llm_calls=run.llm_calls,
                    reply=reply.replace("\n", " ")[:280],
                    detail=json.dumps(
                        [{"tool": a["tool"], "args": a.get("args")} for a in audit],
                        ensure_ascii=False,
                    )[:200],
                )
            )
        except BudgetExhausted as exc:
            run.results.append(TaskResult(task_id, label, "skip", detail=str(exc)))
        except ProviderQuota as exc:
            run.unavailable = True
            run.unavailable_reason = str(exc)
            run.results.append(TaskResult(task_id, label, "quota", detail=str(exc)))
            print(f"[quota] {cfg.name} indisponível: {exc}", flush=True)
        except Exception as exc:
            print(f"[erro] {cfg.name} {task_id}: {exc}", flush=True)
            traceback.print_exc()
            run.results.append(
                TaskResult(task_id, label, "errou", detail=f"{type(exc).__name__}: {exc}")
            )

    return run


def _median(values: list[float]) -> float:
    return statistics.median(values) if values else 0.0


def write_markdown(runs: list[ProviderRun]) -> None:
    lines = [
        "# Comparativo de provedores (Fase 4)",
        "",
        "Mesmas 10 tarefas · classificação determinística · "
        f"teto {MAX_LLM_CALLS} chamadas LLM por provedor · custo real tier gratuito = R$ 0.",
        "",
        "## Resumo",
        "",
        "| Provedor | Modelo | Acertos/10 | Invenções | Latência mediana (s) | Tokens médios (in+out) | Custo hipotético Σ | Calls LLM | Status |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for run in runs:
        if not run.cfg.available and not run.results:
            lines.append(
                f"| {run.cfg.name} | {run.cfg.model} | — | — | — | — | — | 0 | "
                f"pulado ({run.cfg.skip_reason}) |"
            )
            continue
        scored = [r for r in run.results if r.status in {"acertou", "errou", "inventou"}]
        acertos = sum(1 for r in scored if r.status == "acertou")
        inventou = sum(1 for r in run.results if r.status == "inventou")
        lats = [r.latency_s for r in run.results if r.latency_s > 0]
        toks = [r.input_tokens + r.output_tokens for r in run.results if r.input_tokens or r.output_tokens]
        cost = sum(r.cost_brl for r in run.results)
        status = "ok"
        if run.unavailable:
            status = f"cota/indisponível: {run.unavailable_reason[:60]}"
        lines.append(
            f"| {run.cfg.name} | `{run.cfg.model}` | {acertos}/{len(scored) or 10} | "
            f"{inventou} | {_median(lats):.2f} | "
            f"{(sum(toks)/len(toks) if toks else 0):.0f} | R$ {cost:.6f} | "
            f"{run.llm_calls} | {status} |"
        )

    lines += ["", "## Por tarefa", ""]
    task_ids = [f"T{i}" for i in range(1, 11)]
    header = "| Tarefa | " + " | ".join(r.cfg.name for r in runs) + " |"
    sep = "| --- | " + " | ".join("---" for _ in runs) + " |"
    lines += [header, sep]
    by_provider = {r.cfg.name: {x.task_id: x for x in r.results} for r in runs}
    labels = {}
    for r in runs:
        for x in r.results:
            labels[x.task_id] = x.label
    for tid in task_ids:
        cells = []
        for r in runs:
            item = by_provider[r.cfg.name].get(tid)
            if not item:
                cells.append("—")
            else:
                cells.append(f"**{item.status}** ({item.latency_s:.1f}s)")
        lines.append(f"| {tid} {labels.get(tid, '')} | " + " | ".join(cells) + " |")

    lines += ["", "## Respostas brutas (resumo)", ""]
    for run in runs:
        lines.append(f"### {run.cfg.name} (`{run.cfg.model}`)")
        lines.append("")
        if run.cfg.skip_reason and not run.results:
            lines.append(f"_Pulado: {run.cfg.skip_reason}_")
            lines.append("")
            continue
        for item in run.results:
            lines.append(
                f"- **{item.task_id}** [{item.status}] "
                f"in={item.input_tokens} out={item.output_tokens} "
                f"R$ {item.cost_brl:.6f}"
            )
            lines.append(f"  - {item.reply or item.detail}")
        lines.append("")

    lines += [
        "## Cotas gratuitas (referência)",
        "",
        "| Provedor | Cota típica | Observação |",
        "| --- | --- | --- |",
        "| Gemini | ~500 req/dia (Flash-Lite) | AI Studio free |",
        "| Groq | ~1000 req/dia · 200k tokens/dia | `openai/gpt-oss-120b` |",
        "| OpenRouter | ~50 req/dia (:free sem crédito) | só modelos `:free` |",
        "",
    ]
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(f"Escrito: {OUT_MD}", flush=True)


def main() -> int:
    load_dotenv(ROOT / ".env")
    runs = [run_provider(cfg) for cfg in list_provider_configs()]
    write_markdown(runs)
    print("\n=== RESUMO ===", flush=True)
    for run in runs:
        scored = [r for r in run.results if r.status in {"acertou", "errou", "inventou"}]
        acertos = sum(1 for r in scored if r.status == "acertou")
        inventou = sum(1 for r in run.results if r.status == "inventou")
        print(
            f"{run.cfg.name}: {acertos}/{len(scored) or 0} acertos, "
            f"{inventou} invenções, {run.llm_calls} calls"
            + (f" | {run.unavailable_reason}" if run.unavailable else ""),
            flush=True,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
