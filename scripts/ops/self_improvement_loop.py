from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo


ALT_LEAK_RE = re.compile(
    r"\b(?:correta|incorreta|corretas|incorretas|otirabag)\b",
    flags=re.IGNORECASE,
)


@dataclass
class QualityMetrics:
    total_questions: int
    qa_total: int
    qa_approved: int
    qa_rejected: int
    qa_approval_pct: float
    schema_valid_pct: float
    alt_leak_pct: float
    planalto_confirmed_pct: float
    area_diversity: int
    packs_count: int
    score: float
    reasons: dict[str, int]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Loop de auto-verificação e auto-aprimoramento do MVP Mister Law."
    )
    parser.add_argument("--project-root", default=".")
    parser.add_argument("--output-root", default="outputs")
    parser.add_argument("--timezone", default="America/Sao_Paulo")
    parser.add_argument("--end-at", default="")
    parser.add_argument("--cycle-hours", type=int, default=1)
    parser.add_argument("--max-cycles", type=int, default=0)
    parser.add_argument("--sleep-seconds", type=int, default=15)
    parser.add_argument("--pilot-base", type=int, default=220)
    parser.add_argument("--pilot-min", type=int, default=100)
    parser.add_argument("--pilot-max", type=int, default=320)
    parser.add_argument("--pilot-step", type=int, default=20)
    parser.add_argument("--max-retries", type=int, default=2)
    parser.add_argument("--timeout-seconds", type=int, default=3300)
    parser.add_argument("--qa-target-pct", type=float, default=97.5)
    parser.add_argument("--schema-target-pct", type=float, default=99.0)
    parser.add_argument("--max-alt-leak-pct", type=float, default=3.0)
    parser.add_argument("--checkpoint-hours", type=int, default=12)
    parser.add_argument("--checkpoint-script", default="scripts/ops/checkpoint_12h.py")
    return parser.parse_args()


def normalize_text(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    return "".join(ch for ch in normalized if not unicodedata.combining(ch)).casefold()


def find_latest_matching_pdf(
    base_dirs: list[Path], *, required_tokens: list[str], optional_tokens: list[str] | None = None
) -> Path | None:
    candidates: list[tuple[int, float, Path]] = []
    normalized_required = [normalize_text(token) for token in required_tokens]
    normalized_optional = [normalize_text(token) for token in (optional_tokens or [])]

    for base in base_dirs:
        if not base.exists():
            continue
        for file_path in base.rglob("*.pdf"):
            name = normalize_text(file_path.name)
            if not all(token in name for token in normalized_required):
                continue
            optional_score = sum(1 for token in normalized_optional if token in name)
            candidates.append((optional_score, file_path.stat().st_mtime, file_path))

    if not candidates:
        return None
    candidates.sort(key=lambda row: (row[0], row[1]), reverse=True)
    return candidates[0][2]


def resolve_input_pdfs(project_root: Path) -> dict[str, Path]:
    home = Path.home()
    search_roots = [project_root, home / "Downloads"]
    resolved: dict[str, Path | None] = {}

    resolved["oab"] = find_latest_matching_pdf(
        search_roots,
        required_tokens=["oab", "quest"],
        optional_tokens=["5 000", "comentadas", "como passar"],
    )
    resolved["tcc"] = find_latest_matching_pdf(
        search_roots,
        required_tokens=["tcc", "joao", "pedro"],
        optional_tokens=["final", "atualizacoes"],
    )
    resolved["legal_dict"] = find_latest_matching_pdf(
        search_roots,
        required_tokens=["dicionario", "juridico"],
    )
    resolved["pt_dict"] = find_latest_matching_pdf(
        search_roots,
        required_tokens=["dicionario-pt"],
    )

    final: dict[str, Path] = {}
    for key, path in resolved.items():
        if not path:
            raise FileNotFoundError(f"Arquivo PDF obrigatório não encontrado para: {key}")
        final[key] = path
    return final


def run_cmd(command: list[str], *, cwd: Path, log_path: Path, timeout_seconds: int) -> tuple[int, bool]:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("w", encoding="utf-8") as log_fh:
        process = subprocess.Popen(
            command,
            cwd=cwd,
            stdout=log_fh,
            stderr=subprocess.STDOUT,
            text=True,
        )
        try:
            code = process.wait(timeout=timeout_seconds)
            return code, False
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=20)
            log_fh.write("\n[self-improvement-loop] timeout: processo encerrado.\n")
            return 124, True


def detect_cli_command(project_root: Path) -> list[str]:
    probe = subprocess.run(
        [sys.executable, "-m", "mister_law.cli", "--help"],
        cwd=project_root,
        text=True,
        capture_output=True,
        check=False,
    )
    text = f"{probe.stdout}\n{probe.stderr}"
    if "run-mvp" not in text:
        raise RuntimeError("Comando run-mvp não detectado em mister_law.cli --help")
    return [sys.executable, "-m", "mister_law.cli", "run-mvp"]


def get_latest_run_dir(output_root: Path, started_after: datetime) -> Path | None:
    runs = [p for p in output_root.glob("run_*") if p.is_dir()]
    if not runs:
        return None
    runs.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    threshold = started_after.timestamp() - 120
    for run in runs:
        if run.stat().st_mtime >= threshold:
            return run
    return runs[0]


def read_json(path: Path, fallback: Any) -> Any:
    if not path.exists():
        return fallback
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return fallback


def compute_quality_metrics(run_dir: Path) -> QualityMetrics:
    qa = read_json(run_dir / "reports" / "qa_report.json", {})
    packs = read_json(run_dir / "reports" / "packs_manifest.json", [])
    canonical_path = run_dir / "datasets" / "question_canonical.jsonl"
    internal_path = run_dir / "datasets" / "question_internal.jsonl"

    total = 0
    schema_valid = 0
    area_set: set[str] = set()
    leak_count = 0
    with canonical_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            total += 1
            try:
                row = json.loads(line)
            except Exception:
                continue
            enunciado = str(row.get("enunciado", "")).strip()
            gabarito = str(row.get("gabarito", "")).strip().upper()
            area = str(row.get("area", "")).strip()
            area_set.add(area or "Geral")

            valid = len(enunciado) >= 20 and gabarito in {"A", "B", "C", "D", "E"}
            for alt in ("A", "B", "C", "D"):
                valid = valid and bool(str(row.get(alt, "")).strip())
                if ALT_LEAK_RE.search(str(row.get(alt, ""))):
                    leak_count += 1
            if valid:
                schema_valid += 1

    planalto_confirmed = 0
    internal_total = 0
    if internal_path.exists():
        with internal_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                internal_total += 1
                try:
                    row = json.loads(line)
                except Exception:
                    continue
                flags = row.get("qa_flags", [])
                if isinstance(flags, list) and "planalto_confirmed" in flags:
                    planalto_confirmed += 1

    qa_total = int(qa.get("total_records", total) or total)
    qa_approved = int(qa.get("approved_records", total) or total)
    qa_rejected = int(qa.get("rejected_records", 0) or 0)
    qa_pct = round((qa_approved / max(1, qa_total)) * 100, 2)
    schema_pct = round((schema_valid / max(1, total)) * 100, 2)
    leak_pct = round((leak_count / max(1, total * 4)) * 100, 2)
    planalto_pct = round((planalto_confirmed / max(1, internal_total)) * 100, 2)
    packs_count = len(packs)
    area_diversity = len(area_set)

    score = (
        0.40 * qa_pct
        + 0.25 * schema_pct
        + 0.15 * max(0.0, 100.0 - min(100.0, leak_pct * 4))
        + 0.10 * min(100.0, planalto_pct)
        + 0.10 * min(100.0, area_diversity * 20)
    )
    score = round(score, 2)

    reasons = qa.get("reasons", {}) if isinstance(qa.get("reasons", {}), dict) else {}
    return QualityMetrics(
        total_questions=total,
        qa_total=qa_total,
        qa_approved=qa_approved,
        qa_rejected=qa_rejected,
        qa_approval_pct=qa_pct,
        schema_valid_pct=schema_pct,
        alt_leak_pct=leak_pct,
        planalto_confirmed_pct=planalto_pct,
        area_diversity=area_diversity,
        packs_count=packs_count,
        score=score,
        reasons=reasons,
    )


def propose_next_pilot(
    current_pilot: int,
    metrics: QualityMetrics,
    *,
    pilot_min: int,
    pilot_max: int,
    pilot_step: int,
    qa_target: float,
    schema_target: float,
    max_leak: float,
) -> tuple[int, list[str]]:
    reasons: list[str] = []
    next_pilot = current_pilot
    if (
        metrics.qa_approval_pct < qa_target
        or metrics.schema_valid_pct < schema_target
        or metrics.alt_leak_pct > max_leak
    ):
        next_pilot = max(pilot_min, current_pilot - pilot_step)
        reasons.append("Modo estabilidade: qualidade abaixo do alvo.")
    elif (
        metrics.qa_approval_pct >= qa_target + 0.3
        and metrics.schema_valid_pct >= schema_target
        and metrics.alt_leak_pct <= max_leak / 2
    ):
        next_pilot = min(pilot_max, current_pilot + pilot_step)
        reasons.append("Modo throughput: qualidade estável, ampliando volume.")
    else:
        reasons.append("Modo manutenção: mantendo pilot-size atual.")

    if metrics.area_diversity < 2:
        reasons.append("Baixa diversidade de áreas: priorizar expansão de taxonomia/classificação.")
    if metrics.packs_count < 1:
        reasons.append("Sem pack gerado: revisar Product Composer antes do próximo ciclo.")
    return next_pilot, reasons


def write_autoverification_report(run_dir: Path, metrics: QualityMetrics, recommendations: list[str]) -> None:
    reports_dir = run_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "run_dir": str(run_dir),
        "metrics": {
            "total_questions": metrics.total_questions,
            "qa_total": metrics.qa_total,
            "qa_approved": metrics.qa_approved,
            "qa_rejected": metrics.qa_rejected,
            "qa_approval_pct": metrics.qa_approval_pct,
            "schema_valid_pct": metrics.schema_valid_pct,
            "alt_leak_pct": metrics.alt_leak_pct,
            "planalto_confirmed_pct": metrics.planalto_confirmed_pct,
            "area_diversity": metrics.area_diversity,
            "packs_count": metrics.packs_count,
            "score": metrics.score,
            "reasons": metrics.reasons,
        },
        "recommendations": recommendations,
    }
    (reports_dir / "auto_verification.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    md = [
        "# Auto Verification Report",
        "",
        f"- Gerado em: {payload['generated_at']}",
        f"- Run dir: {payload['run_dir']}",
        "",
        "## Métricas",
        f"- Score global: {metrics.score}",
        f"- QA aprovação: {metrics.qa_approval_pct}%",
        f"- Schema válido: {metrics.schema_valid_pct}%",
        f"- Vazamento em alternativas: {metrics.alt_leak_pct}%",
        f"- Planalto confirmado: {metrics.planalto_confirmed_pct}%",
        f"- Diversidade de áreas: {metrics.area_diversity}",
        f"- Packs gerados: {metrics.packs_count}",
        "",
        "## Recomendações",
    ]
    for item in recommendations:
        md.append(f"- {item}")
    (reports_dir / "auto_verification.md").write_text("\n".join(md) + "\n", encoding="utf-8")


def log(master_log: Path, message: str) -> None:
    line = f"[{datetime.now().isoformat(timespec='seconds')}] {message}"
    master_log.parent.mkdir(parents=True, exist_ok=True)
    with master_log.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    print(line, flush=True)


def maybe_trigger_checkpoint(
    *,
    project_root: Path,
    output_root: Path,
    checkpoint_script: Path,
    hours: int,
    log_path: Path,
) -> None:
    if hours <= 0:
        return
    if not checkpoint_script.exists():
        log(log_path, f"Checkpoint script não encontrado: {checkpoint_script}")
        return
    command = [
        sys.executable,
        str(checkpoint_script),
        "--project-root",
        str(project_root),
        "--output-root",
        str(output_root),
        "--hours",
        str(hours),
    ]
    code, timed_out = run_cmd(
        command,
        cwd=project_root,
        log_path=log_path.parent / "checkpoint_runner.log",
        timeout_seconds=1800,
    )
    log(log_path, f"checkpoint executed: exit={code} timeout={timed_out} window={hours}h")


def main() -> None:
    args = parse_args()
    project_root = Path(args.project_root).expanduser().resolve()
    output_root = (project_root / args.output_root).resolve()
    output_root.mkdir(parents=True, exist_ok=True)

    tz = ZoneInfo(args.timezone)
    now = datetime.now(tz=tz)
    if args.end_at:
        end_at = datetime.fromisoformat(args.end_at.replace("T", " ")).replace(tzinfo=tz)
    else:
        end_at = now + timedelta(hours=12)
    if end_at <= now:
        raise RuntimeError("end-at precisa estar no futuro.")

    input_pdfs = resolve_input_pdfs(project_root)
    base_cmd = detect_cli_command(project_root)

    loop_id = datetime.now().strftime("self_improvement_%Y%m%d_%H%M%S")
    loop_dir = output_root / loop_id
    cycles_dir = loop_dir / "cycles"
    cycles_dir.mkdir(parents=True, exist_ok=True)
    master_log = loop_dir / "master.log"
    summary_jsonl = loop_dir / "summary.jsonl"
    summary_md = loop_dir / "summary.md"
    improvements_jsonl = loop_dir / "improvement_actions.jsonl"
    checkpoint_script = (project_root / args.checkpoint_script).resolve()

    current_pilot = args.pilot_base
    cycle = 1
    log(master_log, f"Self-improvement loop iniciado. fim={end_at.isoformat()} pilot={current_pilot}")

    while datetime.now(tz=tz) < end_at:
        if args.max_cycles and cycle > args.max_cycles:
            break

        cycle_start = datetime.now(tz=tz)
        cycle_tag = f"cycle_{cycle:03d}"
        cycle_dir = cycles_dir / cycle_tag
        cycle_dir.mkdir(parents=True, exist_ok=True)
        log(master_log, f"[{cycle_tag}] start pilot={current_pilot}")

        test_code, test_timeout = run_cmd(
            [sys.executable, "-m", "pytest", "-q"],
            cwd=project_root,
            log_path=cycle_dir / "tests.log",
            timeout_seconds=900,
        )

        run_code = 1
        run_timeout = False
        retries = 0
        for attempt in range(args.max_retries + 1):
            if attempt > 0:
                retries += 1
            command = [
                *base_cmd,
                "--oab-pdf",
                str(input_pdfs["oab"]),
                "--tcc-pdf",
                str(input_pdfs["tcc"]),
                "--legal-dict-pdf",
                str(input_pdfs["legal_dict"]),
                "--pt-dict-pdf",
                str(input_pdfs["pt_dict"]),
                "--output-dir",
                str(output_root),
                "--pilot-size",
                str(current_pilot),
                "--dr-name",
                "Dr. Joao",
            ]
            run_code, run_timeout = run_cmd(
                command,
                cwd=project_root,
                log_path=cycle_dir / f"run_mvp_attempt_{attempt + 1}.log",
                timeout_seconds=args.timeout_seconds,
            )
            if run_code == 0 and not run_timeout:
                break

        run_dir = get_latest_run_dir(output_root, cycle_start.replace(tzinfo=None))
        metrics: QualityMetrics | None = None
        next_pilot = current_pilot
        recommendations: list[str] = []
        if run_dir and run_code == 0:
            metrics = compute_quality_metrics(run_dir)
            next_pilot, recommendations = propose_next_pilot(
                current_pilot,
                metrics,
                pilot_min=args.pilot_min,
                pilot_max=args.pilot_max,
                pilot_step=args.pilot_step,
                qa_target=args.qa_target_pct,
                schema_target=args.schema_target_pct,
                max_leak=args.max_alt_leak_pct,
            )
            write_autoverification_report(run_dir, metrics, recommendations)
        else:
            recommendations = [
                "Run não concluído com sucesso.",
                "Revalidar ambiente, entradas PDF e conectividade de fontes.",
                "Reduzir pilot-size no próximo ciclo para recuperação.",
            ]
            next_pilot = max(args.pilot_min, current_pilot - args.pilot_step)

        cycle_end = datetime.now(tz=tz)
        payload = {
            "cycle": cycle,
            "cycle_tag": cycle_tag,
            "started_at": cycle_start.isoformat(timespec="seconds"),
            "finished_at": cycle_end.isoformat(timespec="seconds"),
            "pilot_size": current_pilot,
            "next_pilot_size": next_pilot,
            "tests_exit": test_code,
            "tests_timeout": test_timeout,
            "run_exit": run_code,
            "run_timeout": run_timeout,
            "retries": retries,
            "run_dir": str(run_dir) if run_dir else "",
            "metrics": {
                "score": metrics.score if metrics else 0.0,
                "qa_approval_pct": metrics.qa_approval_pct if metrics else 0.0,
                "schema_valid_pct": metrics.schema_valid_pct if metrics else 0.0,
                "alt_leak_pct": metrics.alt_leak_pct if metrics else 100.0,
                "area_diversity": metrics.area_diversity if metrics else 0,
                "packs_count": metrics.packs_count if metrics else 0,
            },
            "recommendations": recommendations,
        }
        with summary_jsonl.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, ensure_ascii=False) + "\n")
        with improvements_jsonl.open("a", encoding="utf-8") as fh:
            for rec in recommendations:
                fh.write(
                    json.dumps(
                        {
                            "cycle": cycle,
                            "timestamp": cycle_end.isoformat(timespec="seconds"),
                            "pilot_size": current_pilot,
                            "next_pilot_size": next_pilot,
                            "recommendation": rec,
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
        with summary_md.open("a", encoding="utf-8") as fh:
            fh.write(f"## {cycle_tag}\n")
            fh.write(f"- pilot: {current_pilot} -> next: {next_pilot}\n")
            fh.write(f"- tests_exit: {test_code} | run_exit: {run_code}\n")
            if metrics:
                fh.write(
                    f"- score: {metrics.score} | qa: {metrics.qa_approval_pct}% | "
                    f"schema: {metrics.schema_valid_pct}% | leak: {metrics.alt_leak_pct}%\n"
                )
            fh.write(f"- run_dir: {run_dir}\n")
            for rec in recommendations:
                fh.write(f"- rec: {rec}\n")
            fh.write("\n")

        log(
            master_log,
            (
                f"[{cycle_tag}] end score="
                f"{metrics.score if metrics else 0.0} qa={metrics.qa_approval_pct if metrics else 0.0}% "
                f"next_pilot={next_pilot}"
            ),
        )

        current_pilot = next_pilot
        if args.checkpoint_hours > 0 and (cycle % args.checkpoint_hours == 0):
            maybe_trigger_checkpoint(
                project_root=project_root,
                output_root=output_root,
                checkpoint_script=checkpoint_script,
                hours=args.checkpoint_hours,
                log_path=master_log,
            )

        next_tick = cycle_start + timedelta(hours=args.cycle_hours)
        while datetime.now(tz=tz) < next_tick and datetime.now(tz=tz) < end_at:
            time.sleep(max(1, args.sleep_seconds))
        cycle += 1

    maybe_trigger_checkpoint(
        project_root=project_root,
        output_root=output_root,
        checkpoint_script=checkpoint_script,
        hours=max(12, args.checkpoint_hours),
        log_path=master_log,
    )
    final = {
        "finished_at": datetime.now(tz=tz).isoformat(timespec="seconds"),
        "loop_dir": str(loop_dir),
        "summary_jsonl": str(summary_jsonl),
        "summary_md": str(summary_md),
        "improvements_jsonl": str(improvements_jsonl),
    }
    (loop_dir / "final_status.json").write_text(
        json.dumps(final, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    log(master_log, "Self-improvement loop finalizado.")


if __name__ == "__main__":
    main()
