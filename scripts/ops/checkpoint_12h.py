from __future__ import annotations

import argparse
import json
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

AGENT_STEP_MAP = [
    ("Agent 1 (Orchestrator)", "collect_fgv_sources"),
    ("Agent 2 (FGV Collector)", "collect_fgv_sources"),
    ("Agent 3 (Question Parser)", "parse_questions"),
    ("Agent 4 (QA & Consistency)", "qa_consistency"),
    ("Agent 5 (Legal Article Miner)", "legal_article_mining"),
    ("Agent 6 (Editorial Voice)", "rewrite_editorial_voice"),
    ("Agent 7 (Product Composer)", "compose_product_packs"),
    ("Agent 8 (Growth Intelligence)", "growth_intelligence"),
]

EXPANSION_AGENTS = [
    "Agent 9 (Gabarito Reconciler)",
    "Agent 10 (Planalto Sync Verifier)",
    "Agent 11 (Commercial QA ABNT/Visual Law)",
    "Agent 12 (Distribution & CRM Bridge)",
]

NEXT_ACTIONS = {
    "Agent 1 (Orchestrator)": "elevar governança para janelas de 12h com checkpoints e SLAs",
    "Agent 2 (FGV Collector)": "coletar caderno/tipo e ligar URL oficial por exame",
    "Agent 3 (Question Parser)": "reduzir vazamento de comentário para alternativas",
    "Agent 4 (QA & Consistency)": "aumentar filtros de truncamento e score de confiança",
    "Agent 5 (Legal Article Miner)": "validar diploma por contexto e ampliar cobertura de leis",
    "Agent 6 (Editorial Voice)": "reescrever sem rótulos 'Correta/Incorreta' no comentário final",
    "Agent 7 (Product Composer)": "gerar múltiplos packs por matéria em cada ciclo",
    "Agent 8 (Growth Intelligence)": "conectar incidência por artigo com ângulos de criativo",
    "Agent 9 (Gabarito Reconciler)": "cruzar questão por questão com gabarito oficial FGV",
    "Agent 10 (Planalto Sync Verifier)": "persistir trecho consolidado e hash do artigo validado",
    "Agent 11 (Commercial QA ABNT/Visual Law)": "pontuar escaneabilidade e retenção por bloco",
    "Agent 12 (Distribution & CRM Bridge)": "publicar oferta por matéria e feedback de conversão",
}


@dataclass
class RunSnapshot:
    run_id: str
    run_dir: Path
    generated_at: datetime
    delivered_questions: int
    qa_total: int
    qa_approved: int
    qa_rejected: int
    qa_ratio: float
    unique_articles: int
    packs_docx: int
    packs_pdf: int
    planalto_confirmed: int
    areas: list[str]
    reasons: dict[str, int]
    step_status: dict[str, str]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Gera checkpoint operacional consolidado do Mister Law para janela de N horas."
    )
    parser.add_argument("--project-root", default=".")
    parser.add_argument("--output-root", default="outputs")
    parser.add_argument("--hours", type=int, default=12)
    parser.add_argument("--checkpoint-dir", default="")
    return parser.parse_args()


def read_json(path: Path, fallback: Any) -> Any:
    if not path.exists():
        return fallback
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return fallback


def count_jsonl_lines(path: Path) -> int:
    if not path.exists():
        return 0
    count = 0
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                count += 1
    return count


def parse_generated_at(run_dir: Path) -> datetime:
    manifest = read_json(run_dir / "manifest.json", {})
    raw = str(manifest.get("generated_at", "")).strip()
    if raw:
        try:
            return datetime.fromisoformat(raw.replace("Z", "+00:00")).replace(tzinfo=None)
        except ValueError:
            pass
    return datetime.fromtimestamp(run_dir.stat().st_mtime)


def parse_step_status(run_dir: Path) -> dict[str, str]:
    status_by_step: dict[str, str] = {}
    audit_path = run_dir / "reports" / "audit.jsonl"
    if not audit_path.exists():
        return status_by_step
    with audit_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except Exception:
                continue
            step = str(row.get("step", "")).strip()
            status = str(row.get("status", "")).strip()
            if step:
                status_by_step[step] = status
    return status_by_step


def count_planalto_confirmed(run_dir: Path) -> int:
    internal_path = run_dir / "datasets" / "question_internal.jsonl"
    if not internal_path.exists():
        return 0
    confirmed = 0
    with internal_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except Exception:
                continue
            flags = row.get("qa_flags", [])
            if isinstance(flags, list) and "planalto_confirmed" in flags:
                confirmed += 1
    return confirmed


def load_run(run_dir: Path) -> RunSnapshot | None:
    manifest = read_json(run_dir / "manifest.json", {})
    qa = read_json(run_dir / "reports" / "qa_report.json", {})
    incidences = read_json(run_dir / "reports" / "article_incidence.json", [])
    packs = read_json(run_dir / "reports" / "packs_manifest.json", [])
    dataset_q = count_jsonl_lines(run_dir / "datasets" / "question_canonical.jsonl")
    generated_at = parse_generated_at(run_dir)

    qa_total = int(qa.get("total_records", 0) or 0)
    qa_approved = int(qa.get("approved_records", 0) or 0)
    qa_rejected = int(qa.get("rejected_records", 0) or 0)
    qa_ratio = (qa_approved / qa_total) if qa_total else 0.0

    delivered = int(manifest.get("pilot_size_delivered", 0) or 0)
    if delivered <= 0:
        delivered = dataset_q

    unique_articles = len(
        {
            (
                str(item.get("materia", "")).strip(),
                str(item.get("artigo_norm", "")).strip(),
                str(item.get("diploma", "")).strip(),
            )
            for item in incidences
            if str(item.get("artigo_norm", "")).strip()
        }
    )
    areas = sorted(
        {
            str(item.get("materia", "")).strip()
            for item in incidences
            if str(item.get("materia", "")).strip()
        }
    )
    docx_count = 0
    pdf_count = 0
    for pack in packs:
        assets = pack.get("assets_word_pdf", {})
        if assets.get("docx"):
            docx_count += 1
        if assets.get("pdf"):
            pdf_count += 1

    return RunSnapshot(
        run_id=str(manifest.get("run_id", run_dir.name)),
        run_dir=run_dir,
        generated_at=generated_at,
        delivered_questions=delivered,
        qa_total=qa_total,
        qa_approved=qa_approved,
        qa_rejected=qa_rejected,
        qa_ratio=qa_ratio,
        unique_articles=unique_articles,
        packs_docx=docx_count,
        packs_pdf=pdf_count,
        planalto_confirmed=count_planalto_confirmed(run_dir),
        areas=areas,
        reasons=qa.get("reasons", {}) if isinstance(qa.get("reasons", {}), dict) else {},
        step_status=parse_step_status(run_dir),
    )


def collect_window_runs(output_root: Path, hours: int) -> list[RunSnapshot]:
    now = datetime.now()
    since = now - timedelta(hours=hours)
    snapshots: list[RunSnapshot] = []
    for run_dir in sorted(output_root.glob("run_*")):
        if not run_dir.is_dir():
            continue
        snapshot = load_run(run_dir)
        if not snapshot:
            continue
        if snapshot.generated_at >= since:
            snapshots.append(snapshot)
    snapshots.sort(key=lambda item: item.generated_at)
    return snapshots


def summarize_agent_status(snapshots: list[RunSnapshot]) -> dict[str, dict[str, int | str]]:
    summary: dict[str, dict[str, int | str]] = {}
    for agent_name, step in AGENT_STEP_MAP:
        ok_count = 0
        error_count = 0
        for snap in snapshots:
            status = snap.step_status.get(step, "")
            if status == "ok":
                ok_count += 1
            elif status == "error":
                error_count += 1
        state = "ativo" if ok_count > 0 and error_count == 0 else "parcial"
        if ok_count == 0 and error_count == 0:
            state = "pendente"
        summary[agent_name] = {
            "state": state,
            "ok_runs": ok_count,
            "error_runs": error_count,
            "next": NEXT_ACTIONS[agent_name],
        }

    base_runs = len(snapshots)
    for extra in EXPANSION_AGENTS:
        summary[extra] = {
            "state": "planejado",
            "ok_runs": 0,
            "error_runs": 0,
            "next": NEXT_ACTIONS[extra],
            "base_runs": base_runs,
        }
    return summary


def build_payload(snapshots: list[RunSnapshot], hours: int) -> dict[str, Any]:
    now = datetime.now().isoformat(timespec="seconds")
    if not snapshots:
        return {
            "generated_at": now,
            "hours_window": hours,
            "runs_in_window": 0,
            "message": "Sem runs no período informado.",
            "agents": summarize_agent_status([]),
        }

    questions = sum(s.delivered_questions for s in snapshots)
    qa_total = sum(s.qa_total for s in snapshots)
    qa_approved = sum(s.qa_approved for s in snapshots)
    qa_rejected = sum(s.qa_rejected for s in snapshots)
    avg_ratio = (qa_approved / qa_total) if qa_total else 0.0
    avg_articles = sum(s.unique_articles for s in snapshots) / len(snapshots)
    total_planalto = sum(s.planalto_confirmed for s in snapshots)
    packs_docx = sum(s.packs_docx for s in snapshots)
    packs_pdf = sum(s.packs_pdf for s in snapshots)

    reasons = Counter()
    areas = Counter()
    for snap in snapshots:
        reasons.update(snap.reasons)
        areas.update(snap.areas)

    best_run = max(
        snapshots,
        key=lambda s: (round(s.qa_ratio, 4), s.delivered_questions, s.unique_articles),
    )
    worst_run = min(
        snapshots,
        key=lambda s: (round(s.qa_ratio, 4), s.delivered_questions, -s.unique_articles),
    )
    agents = summarize_agent_status(snapshots)

    return {
        "generated_at": now,
        "hours_window": hours,
        "runs_in_window": len(snapshots),
        "window_start": snapshots[0].generated_at.isoformat(timespec="seconds"),
        "window_end": snapshots[-1].generated_at.isoformat(timespec="seconds"),
        "kpis": {
            "questions_delivered": questions,
            "qa_total": qa_total,
            "qa_approved": qa_approved,
            "qa_rejected": qa_rejected,
            "qa_approval_pct": round(avg_ratio * 100, 2),
            "avg_unique_articles_per_run": round(avg_articles, 2),
            "planalto_confirmed_total": total_planalto,
            "packs_docx_total": packs_docx,
            "packs_pdf_total": packs_pdf,
        },
        "top_rejection_reasons": reasons.most_common(10),
        "top_areas": areas.most_common(10),
        "best_run": {
            "run_id": best_run.run_id,
            "qa_approval_pct": round(best_run.qa_ratio * 100, 2),
            "delivered_questions": best_run.delivered_questions,
            "run_dir": str(best_run.run_dir),
        },
        "worst_run": {
            "run_id": worst_run.run_id,
            "qa_approval_pct": round(worst_run.qa_ratio * 100, 2),
            "delivered_questions": worst_run.delivered_questions,
            "run_dir": str(worst_run.run_dir),
        },
        "agents": agents,
        "next_12h_objectives": [
            "Aumentar cobertura para múltiplas matérias além de Ética Profissional.",
            "Implementar reconciliador de gabarito oficial FGV por exame/caderno.",
            "Persistir vínculo artigo->trecho consolidado do Planalto com hash e URL.",
            "Gerar mais de 1 pack por run com priorização por incidência real.",
        ],
    }


def payload_to_markdown(payload: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append("# Checkpoint Operacional 12h - Mister Law")
    lines.append("")
    lines.append(f"- Gerado em: {payload.get('generated_at', '')}")
    lines.append(f"- Janela (horas): {payload.get('hours_window', 12)}")
    lines.append(f"- Runs no período: {payload.get('runs_in_window', 0)}")
    if payload.get("window_start"):
        lines.append(f"- Período analisado: {payload['window_start']} até {payload['window_end']}")
    if payload.get("message"):
        lines.append(f"- Observação: {payload['message']}")
        return "\n".join(lines) + "\n"

    kpis = payload["kpis"]
    lines.append("")
    lines.append("## KPIs consolidados")
    lines.append(f"- Questões entregues: {kpis['questions_delivered']}")
    lines.append(f"- QA aprovadas: {kpis['qa_approved']}/{kpis['qa_total']} ({kpis['qa_approval_pct']}%)")
    lines.append(f"- QA rejeitadas: {kpis['qa_rejected']}")
    lines.append(f"- Artigos únicos médios por run: {kpis['avg_unique_articles_per_run']}")
    lines.append(f"- Vinculações Planalto confirmadas: {kpis['planalto_confirmed_total']}")
    lines.append(f"- Packs DOCX/PDF: {kpis['packs_docx_total']}/{kpis['packs_pdf_total']}")

    lines.append("")
    lines.append("## Runs de referência")
    best = payload["best_run"]
    worst = payload["worst_run"]
    lines.append(
        "- Melhor run: "
        f"{best['run_id']} | QA {best['qa_approval_pct']}% | "
        f"questões {best['delivered_questions']} | {best['run_dir']}"
    )
    lines.append(
        "- Run mais fraca: "
        f"{worst['run_id']} | QA {worst['qa_approval_pct']}% | "
        f"questões {worst['delivered_questions']} | {worst['run_dir']}"
    )

    lines.append("")
    lines.append("## Top gargalos QA")
    for reason, qty in payload.get("top_rejection_reasons", []):
        lines.append(f"- {reason}: {qty}")

    lines.append("")
    lines.append("## Cobertura por área")
    for area, qty in payload.get("top_areas", []):
        lines.append(f"- {area}: {qty} runs")

    lines.append("")
    lines.append("## Status por agente")
    for agent_name, info in payload.get("agents", {}).items():
        lines.append(
            "- "
            f"{agent_name}: estado={info.get('state')} | ok_runs={info.get('ok_runs', 0)} "
            f"| error_runs={info.get('error_runs', 0)} | próximo={info.get('next', '')}"
        )

    lines.append("")
    lines.append("## Próximas 12h")
    for item in payload.get("next_12h_objectives", []):
        lines.append(f"- {item}")

    return "\n".join(lines) + "\n"


def main() -> None:
    args = parse_args()
    project_root = Path(args.project_root).expanduser().resolve()
    output_root = (project_root / args.output_root).resolve()
    checkpoint_root = (
        Path(args.checkpoint_dir).expanduser().resolve()
        if args.checkpoint_dir
        else output_root / "checkpoints"
    )
    checkpoint_root.mkdir(parents=True, exist_ok=True)

    snapshots = collect_window_runs(output_root, hours=args.hours)
    payload = build_payload(snapshots, hours=args.hours)
    markdown = payload_to_markdown(payload)

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    json_path = checkpoint_root / f"checkpoint_{args.hours}h_{ts}.json"
    md_path = checkpoint_root / f"checkpoint_{args.hours}h_{ts}.md"
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(markdown, encoding="utf-8")

    print(str(md_path))
    print(str(json_path))


if __name__ == "__main__":
    main()
