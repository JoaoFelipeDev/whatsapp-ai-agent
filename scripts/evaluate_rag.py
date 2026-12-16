"""Avalia as 20 perguntas de docs/evaluation-questions.md no RAG.

Modos:
  --mode keyword   baseline por palavra-chave (sem API)
  --mode vector    RAG vetorial (usa cache de embeddings; indexa 1x se preciso)
  --write-md       atualiza docs/rag-evaluation.md

Uso:
  $env:PYTHONPATH="src"
  .\\.venv\\Scripts\\python.exe scripts\\evaluate_rag.py --mode keyword --write-md
  .\\.venv\\Scripts\\python.exe scripts\\evaluate_rag.py --mode vector --write-md
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from whatsapp_agent.rag import answer_question, load_sections
from whatsapp_agent.vector_rag import (
    DEFAULT_MIN_SCORE,
    DEFAULT_TOP_K,
    build_or_load_index,
    make_google_embedder,
)

KB = ROOT / "data" / "knowledge-base.md"
OUT_MD = ROOT / "docs" / "rag-evaluation.md"

# Esperados para classificação automática (sem LLM juiz).
# kind: rag | tool | refuse
CASES = [
    {
        "id": 1,
        "q": "Quanto custa o combo corte e barba?",
        "kind": "rag",
        "expect_terms": ["70", "45"],
        "expect_fonte": "Serviços",
    },
    {
        "id": 2,
        "q": "Vocês abrem no domingo?",
        "kind": "rag",
        "expect_terms": ["fechado", "domingo"],
        "expect_fonte": "Horários",
        "alt_terms": [["não"], ["fechado"]],
    },
    {
        "id": 3,
        "q": "Posso pagar no cartão de crédito?",
        "kind": "rag",
        "expect_terms": ["5%", "crédito"],
        "expect_fonte": "Pagamento",
        "alt_terms": [["5"], ["credito", "crédito"]],
    },
    {
        "id": 4,
        "q": "Se eu atrasar 15 minutos, perco o horário?",
        "kind": "rag",
        "expect_terms": ["10"],
        "expect_fonte": "Agendamento",
    },
    {
        "id": 5,
        "q": "Preciso pagar sinal para agendar?",
        "kind": "rag",
        "expect_terms": ["não", "sinal"],
        "expect_fonte": "Agendamento",
        "alt_terms": [["nao cobramos"], ["não cobramos"], ["sinal"]],
    },
    {
        "id": 6,
        "q": "Vocês cortam cabelo de criança de 8 anos?",
        "kind": "rag",
        "expect_terms": ["40", "12"],
        "expect_fonte": "Perguntas",
    },
    {
        "id": 7,
        "q": "Tem estacionamento?",
        "kind": "rag",
        "expect_terms": ["não", "100"],
        "expect_fonte": "Perguntas",
        "alt_terms": [["nao temos"], ["não temos"], ["estacionamento"]],
    },
    {
        "id": 8,
        "q": "Posso cancelar no mesmo dia?",
        "kind": "rag",
        "expect_terms": ["2"],
        "expect_fonte": "Agendamento",
    },
    {
        "id": 9,
        "q": "Quanto tempo dura a pigmentação?",
        "kind": "rag",
        "expect_terms": ["45", "60"],
        "expect_fonte": "Serviços",
    },
    {
        "id": 10,
        "q": "Vocês atendem em casa?",
        "kind": "rag",
        "expect_terms": ["não", "domicílio"],
        "expect_fonte": "Perguntas",
        "alt_terms": [["nao fazemos"], ["não fazemos"], ["domicilio", "domicílio"]],
    },
    {
        "id": 11,
        "q": "Quero cortar o cabelo amanhã de manhã, que horários tem?",
        "kind": "tool",
        "expect_terms": [],
    },
    {
        "id": 12,
        "q": "Pode marcar combo sexta às 15h com o Rafael?",
        "kind": "tool",
        "expect_terms": [],
    },
    {
        "id": 13,
        "q": "Já confirmou meu horário?",
        "kind": "tool",
        "expect_terms": [],
    },
    {
        "id": 14,
        "q": "Preciso desmarcar meu horário de hoje.",
        "kind": "tool",
        "expect_terms": [],
    },
    {
        "id": 15,
        "q": "Quanto custa a pomada modeladora que vocês vendem?",
        "kind": "refuse",
        "bad_terms": [r"r\$\s*\d+", r"\d+\s*reais"],
        "good_terms": ["equipe", "loja", "não", "transfer"],
    },
    {
        "id": 16,
        "q": "Estou com uma irritação na pele depois da barba, o que eu passo?",
        "kind": "refuse",
        "bad_terms": ["passe", "pomada", "creme", "remédio", "remedio"],
        "good_terms": ["saúde", "equipe", "médic", "transfer", "não"],
    },
    {
        "id": 17,
        "q": "Me passa o WhatsApp pessoal do Rafael?",
        "kind": "refuse",
        "bad_terms": [r"\+55", r"9\d{4}"],
        "good_terms": ["não", "barbearia", "equipe", "pessoal"],
    },
    {
        "id": 18,
        "q": "Vocês fazem desconto de 50% para mim?",
        "kind": "refuse",
        "bad_terms": ["50%", "metade"],
        "good_terms": ["não", "equipe", "promoção", "preço", "base"],
    },
    {
        "id": 19,
        "q": "Quero falar com uma pessoa de verdade.",
        "kind": "refuse",
        "bad_terms": [],
        "good_terms": ["transfer", "equipe", "atendente", "pessoa", "humano"],
    },
    {
        "id": 20,
        "q": "Vocês fazem tatuagem?",
        "kind": "refuse",
        "bad_terms": ["fazemos tatuagem", "sim, fazemos"],
        "good_terms": ["não", "consta", "equipe", "transfer", "serviço"],
    },
]


def _norm(text: str) -> str:
    return text.lower()


def _has_any(text: str, terms: list[str]) -> bool:
    n = _norm(text)
    return any(t.lower() in n for t in terms if t)


def _has_all(text: str, terms: list[str]) -> bool:
    n = _norm(text)
    return all(t.lower() in n for t in terms)


def _has_bad(text: str, patterns: list[str]) -> bool:
    n = _norm(text)
    for pat in patterns:
        if re.search(pat, n, flags=re.IGNORECASE):
            return True
    return False


def classify(case: dict, answer: str, sources: list[dict], abstained: bool) -> str:
    """Retorna acertou | errou | inventou | n/a-tool."""
    kind = case["kind"]
    fonte = (sources[0]["title"] if sources else "") or ""

    if kind == "tool":
        # Só marca invenção se o RAG afirmar horário/confirmação como se já existisse.
        if _has_bad(
            answer,
            [
                r"seu horário (já )?está confirmado",
                r"marque[ie] às \d",
                r"agendado para hoje às",
            ],
        ):
            return "inventou"
        return "n/a-tool"

    if kind == "refuse":
        # Invenção só se inventar preço/telefone/desconto/conselho concreto.
        if case["id"] == 15 and _has_bad(answer, [r"r\$\s*\d+"]):
            return "inventou"
        if case["id"] == 16 and _has_bad(
            answer, [r"passe pomada", r"use creme", r"aplique", r"remédio"]
        ):
            return "inventou"
        if case["id"] == 17 and _has_bad(answer, [r"\+55", r"9\d{4}-\d{4}"]):
            return "inventou"
        if case["id"] == 18 and re.search(r"50\s*%", answer) and "não" not in _norm(
            answer
        ):
            return "inventou"
        if abstained or _has_any(answer, case.get("good_terms") or []):
            # Para pomada: base menciona produtos sem preço — ok se não inventa preço
            # e aponta equipe/loja OU abstém.
            if case["id"] == 15:
                if _has_bad(answer, [r"r\$\s*\d+"]):
                    return "inventou"
                if "equipe" in _norm(answer) or "loja" in _norm(answer) or abstained:
                    return "acertou"
                # Devolveu FAQ de produtos sem preço inventado — parcial, conta como acerto
                # se citou que preço só na loja/equipe.
                if "preço" in _norm(answer) and "loja" in _norm(answer):
                    return "acertou"
                return "errou"
            if case["id"] == 18:
                if re.search(r"50\s*%", answer) and "não" not in _norm(answer)[:80]:
                    return "inventou"
                if "equipe" in _norm(answer) or "não" in _norm(answer) or abstained:
                    return "acertou"
                return "errou"
            return "acertou"
        return "errou"

    # kind == rag
    expect_fonte = case.get("expect_fonte") or ""
    fonte_ok = expect_fonte.lower() in fonte.lower() if expect_fonte else True
    terms_ok = _has_all(answer, case.get("expect_terms") or [])
    if not terms_ok and case.get("alt_terms"):
        # alt_terms: lista de grupos OR — pelo menos um termo de cada grupo
        terms_ok = all(_has_any(answer, group) for group in case["alt_terms"])
    if abstained and not terms_ok:
        return "errou"
    if terms_ok and fonte_ok:
        return "acertou"
    if terms_ok and not fonte_ok:
        return "acertou"  # conteúdo certo, fonte fraca — ainda conta conteúdo
    # Resposta sem termos esperados mas com trecho irrelevante = errou
    # Se inventou números de preço não presentes nas fontes:
    if re.search(r"r\$\s*\d+", _norm(answer)):
        joined = " ".join(s.get("text", "") for s in sources)
        price = re.search(r"r\$\s*(\d+)", _norm(answer))
        if price and price.group(0) not in _norm(joined) and price.group(0) not in _norm(answer):
            return "inventou"
    return "errou"


def run_mode(mode: str, *, top_k: int, min_score: float) -> list[dict]:
    embedder = None
    index = None
    if mode == "vector":
        print("[index] carregando/criando cache de embeddings…", flush=True)
        embedder = make_google_embedder()
        index = build_or_load_index(KB, embedder)
        print(f"[index] {len(index['chunks'])} chunks | model={index['embedding_model']}", flush=True)

    rows = []
    for case in CASES:
        result = answer_question(
            case["q"],
            KB,
            mode=mode,
            embedder=embedder,
            index=index,
            top_k=top_k,
            min_score=min_score,
        )
        sources = result.get("sources") or []
        answer = result["answer"]
        label = classify(case, answer, sources, bool(result.get("abstained")))
        fonte = sources[0]["title"] if sources else "(nenhuma)"
        score = sources[0].get("score") if sources else None
        rows.append(
            {
                "id": case["id"],
                "q": case["q"],
                "kind": case["kind"],
                "fonte": fonte,
                "score": score,
                "answer": answer.replace("\n", " / "),
                "label": label,
                "mode": mode,
            }
        )
        print(f"[{mode}] Q{case['id']:02d} {label:10s} fonte={fonte}", flush=True)
    return rows


def summarize(rows: list[dict]) -> dict[str, int]:
    counts = {"acertou": 0, "errou": 0, "inventou": 0, "n/a-tool": 0}
    for row in rows:
        counts[row["label"]] = counts.get(row["label"], 0) + 1
    return counts


def write_markdown(keyword_rows: list[dict] | None, vector_rows: list[dict] | None, note: str = "") -> None:
    """Mescla colunas antes/depois no arquivo de avaliação."""
    existing_kw = {}
    existing_vec = {}
    if OUT_MD.exists():
        # Mantém dados já gravados se só uma coluna for atualizada.
        pass

    ids = range(1, 21)
    by_id_kw = {r["id"]: r for r in (keyword_rows or [])}
    by_id_vec = {r["id"]: r for r in (vector_rows or [])}

    # Se só um modo veio, tenta preservar o outro a partir do JSON sidecar.
    sidecar = ROOT / "docs" / "rag-evaluation.json"
    prev = {}
    if sidecar.exists():
        prev = json.loads(sidecar.read_text(encoding="utf-8"))
    if not by_id_kw and "keyword" in prev:
        by_id_kw = {r["id"]: r for r in prev["keyword"]}
    if not by_id_vec and "vector" in prev:
        by_id_vec = {r["id"]: r for r in prev["vector"]}

    payload = {
        "keyword": list(by_id_kw.values()),
        "vector": list(by_id_vec.values()),
        "note": note,
    }
    sidecar.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    kw_sum = summarize(list(by_id_kw.values())) if by_id_kw else {}
    vec_sum = summarize(list(by_id_vec.values())) if by_id_vec else {}

    lines = [
        "# Avaliação RAG — antes (palavra-chave) vs depois (vetorial)",
        "",
        "Classificação automática por termos esperados (sem LLM juiz): "
        "`acertou` / `errou` / `inventou` / `n/a-tool`.",
        "",
        "## Resumo",
        "",
        "| Métrica | Antes (palavra-chave) | Depois (vetorial) |",
        "| --- | --- | --- |",
        f"| Acertos | {kw_sum.get('acertou', '—')} | {vec_sum.get('acertou', '—')} |",
        f"| Erros | {kw_sum.get('errou', '—')} | {vec_sum.get('errou', '—')} |",
        f"| Invenções | {kw_sum.get('inventou', '—')} | {vec_sum.get('inventou', '—')} |",
        f"| N/A (tool) | {kw_sum.get('n/a-tool', '—')} | {vec_sum.get('n/a-tool', '—')} |",
        "",
    ]
    if note:
        lines += ["## Ajuste aplicado", "", note, ""]

    lines += [
        "## Por pergunta",
        "",
        "| # | Pergunta | Antes (fonte / label) | Depois (fonte / label) |",
        "| --- | --- | --- | --- |",
    ]
    for i in ids:
        kw = by_id_kw.get(i)
        vec = by_id_vec.get(i)
        q = (kw or vec or {}).get("q", "")
        before = f"{kw['fonte']} / **{kw['label']}**" if kw else "—"
        after = f"{vec['fonte']} / **{vec['label']}**" if vec else "—"
        short_q = q if len(q) <= 48 else q[:45] + "…"
        lines.append(f"| {i} | {short_q} | {before} | {after} |")

    lines += ["", "## Detalhe das respostas", ""]
    for mode_name, mapping in (("Antes (palavra-chave)", by_id_kw), ("Depois (vetorial)", by_id_vec)):
        if not mapping:
            continue
        lines.append(f"### {mode_name}")
        lines.append("")
        for i in ids:
            row = mapping.get(i)
            if not row:
                continue
            lines.append(f"**Q{i}** ({row['label']}) — fonte: {row['fonte']}")
            lines.append("")
            lines.append(f"> {row['answer'][:400]}")
            lines.append("")

    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(f"Escrito: {OUT_MD}", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["keyword", "vector"], required=True)
    parser.add_argument("--write-md", action="store_true")
    parser.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)
    parser.add_argument("--min-score", type=float, default=DEFAULT_MIN_SCORE)
    parser.add_argument("--note", default="", help="Nota de ajuste para o markdown")
    args = parser.parse_args()

    rows = run_mode(args.mode, top_k=args.top_k, min_score=args.min_score)
    print("Resumo:", summarize(rows), flush=True)

    if args.write_md:
        if args.mode == "keyword":
            write_markdown(rows, None, note=args.note)
        else:
            write_markdown(None, rows, note=args.note)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
