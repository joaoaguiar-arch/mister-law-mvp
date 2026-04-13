from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

AGENT_LINES = [
    ("Agent 1 (Orchestrator)", "collect_fgv_sources"),
    ("Agent 2 (FGV Collector)", "collect_fgv_sources"),
    ("Agent 3 (Question Parser)", "parse_questions"),
    ("Agent 4 (QA & Consistency)", "qa_consistency"),
    ("Agent 5 (Legal Article Miner)", "legal_article_mining"),
    ("Agent 6 (Editorial Voice)", "rewrite_editorial_voice"),
    ("Agent 7 (Product Composer)", "compose_product_packs"),
    ("Agent 8 (Growth Intelligence)", "growth_intelligence"),
]

NEXT_ACTIONS = {
    "Agent 1 (Orchestrator)": "monitor step SLAs, retries, and hourly governance report",
    "Agent 2 (FGV Collector)": "expand source indexing by exam/caderno granularity",
    "Agent 3 (Question Parser)": "improve boundary segmentation on hard transitions",
    "Agent 4 (QA & Consistency)": "increase anomaly checks and human spot-audit sampling",
    "Agent 5 (Legal Article Miner)": "normalize diploma/article mapping and incidence quality",
    "Agent 6 (Editorial Voice)": "increase style consistency and connector diversity",
    "Agent 7 (Product Composer)": "broaden per-subject product coverage and visual polish",
    "Agent 8 (Growth Intelligence)": "refine creative matrix and conversion hypotheses",
}


@dataclass
class CycleResult:
    cycle_index: int
    started_at: datetime
    finished_at: datetime
    pilot_size: int
    test_exit: int
    mvp_exit: int
    retries_used: int
    timed_out: bool
    run_dir: Path | None
    skipped: bool = False
    skip_reason: str = ""

    @property
    def elapsed_seconds(self) -> float:
        return max(0.0, (self.finished_at - self.started_at).total_seconds())


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run Mister Law MVP hourly until a deadline and generate per-hour reports."
    )
    parser.add_argument("--project-root", default=".")
    parser.add_argument("--output-root", default="outputs")
    parser.add_argument("--end-at", default="")
    parser.add_argument("--timezone", default="America/Sao_Paulo")
    parser.add_argument("--pilot-base", type=int, default=200)
    parser.add_argument("--pilot-step", type=int, default=10)
    parser.add_argument("--pilot-max", type=int, default=260)
    parser.add_argument("--max-retries", type=int, default=2)
    parser.add_argument("--timeout-seconds", type=int, default=3300)
    parser.add_argument("--max-cycles", type=int, default=0)
    parser.add_argument("--sleep-seconds", type=int, default=20)
    parser.add_argument("--checkpoint-hours", type=int, default=12)
    parser.add_argument("--checkpoint-script", default="scripts/ops/checkpoint_12h.py")
    parser.add_argument("--force-now", action="store_true")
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
    resolved: dict[str, Path] = {}

    resolved["oab"] = find_latest_matching_pdf(
        search_roots,
        required_tokens=["oab", "quest"],
        optional_tokens=["5 000", "comentadas", "como passar"],
    )
    resolved["tcc"] = find_latest_matching_pdf(
        search_roots,
        required_tokens=["tcc", "joao", "pedro"],
        optional_tokens=["final", "atualizacoes", "versao final"],
    )
    resolved["legal_dict"] = find_latest_matching_pdf(
        search_roots,
        required_tokens=["dicionario", "juridico"],
    )
    resolved["pt_dict"] = find_latest_matching_pdf(
        search_roots,
        required_tokens=["dicionario-pt"],
    )

    for key, path in resolved.items():
        if not path:
            raise FileNotFoundError(f"Missing required PDF for '{key}'.")

    return resolved


def detect_cli_command(project_root: Path) -> list[str]:
    probe = subprocess.run(
        [sys.executable, "-m", "mister_law.cli", "--help"],
        cwd=project_root,
        text=True,
        capture_output=True,
        check=False,
    )
    help_text = f"{probe.stdout}\n{probe.stderr}"
    if "run-mvp" not in help_text:
        raise RuntimeError("Could not detect 'run-mvp' command in mister_law.cli --help.")
    return [sys.executable, "-m", "mister_law.cli", "run-mvp"]


def now_tz(tz: ZoneInfo) -> datetime:
    return datetime.now(tz=tz)


def parse_end_at(raw: str, tz: ZoneInfo) -> datetime:
    if raw:
        naive = datetime.fromisoformat(raw.replace("T", " "))
        return naive.replace(tzinfo=tz)
    current = now_tz(tz)
    return current.replace(hour=8, minute=0, second=0, microsecond=0)


def create_loop_dir(output_root: Path) -> Path:
    loop_id = datetime.now().strftime("loop_%Y%m%d_%H%M%S")
    loop_dir = output_root / loop_id
    (loop_dir / "cycles").mkdir(parents=True, exist_ok=True)
    return loop_dir


def get_latest_run_dir(output_root: Path, started_after: datetime) -> Path | None:
    runs = [p for p in output_root.glob("run_*") if p.is_dir()]
    if not runs:
        return None
    runs.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    threshold = started_after.timestamp() - 120
    for run_path in runs:
        if run_path.stat().st_mtime >= threshold:
            return run_path
    return runs[0]


def read_json(path: Path, fallback: Any) -> Any:
    if not path.exists():
        return fallback
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return fallback


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    records: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            records.append(json.loads(line))
        except Exception:
            continue
    return records


def summarize_kpis(run_dir: Path) -> dict[str, Any]:
    manifest = read_json(run_dir / "manifest.json", {})
    qa = read_json(run_dir / "reports" / "qa_report.json", {})
    incidences = read_json(run_dir / "reports" / "article_incidence.json", [])
    packs = read_json(run_dir / "reports" / "packs_manifest.json", [])

    total_questions = int(manifest.get("pilot_size_delivered", qa.get("approved_records", 0)) or 0)
    qa_total = int(qa.get("total_records", 0) or 0)
    qa_approved = int(qa.get("approved_records", 0) or 0)
    approval_pct = round((qa_approved / qa_total) * 100, 2) if qa_total else 0.0

    unique_articles = {
        str(item.get("artigo_norm", "")).strip()
        for item in incidences
        if str(item.get("artigo_norm", "")).strip()
    }
    docx_count = 0
    pdf_count = 0
    for pack in packs:
        assets = pack.get("assets_word_pdf", {})
        if assets.get("docx"):
            docx_count += 1
        if assets.get("pdf"):
            pdf_count += 1

    return {
        "questions": total_questions,
        "qa_approved_pct": approval_pct,
        "unique_articles": len(unique_articles),
        "docx_packs": docx_count,
        "pdf_packs": pdf_count,
    }


def summarize_audit(run_dir: Path) -> dict[str, Any]:
    audit_rows = read_jsonl(run_dir / "reports" / "audit.jsonl")
    latest_by_step: dict[str, dict[str, Any]] = {}
    errors: list[str] = []
    retries = 0
    for row in audit_rows:
        step = str(row.get("step", "unknown"))
        latest_by_step[step] = row
        status = str(row.get("status", ""))
        if status == "error":
            msg = str(row.get("message", "")).strip()
            errors.append(f"{step}: {msg}" if msg else step)
        attempt = int(row.get("attempt", 1) or 1)
        retries += max(0, attempt - 1)
    return {
        "latest_by_step": latest_by_step,
        "errors": errors,
        "retries": retries,
    }


def agent_status_lines(latest_by_step: dict[str, dict[str, Any]]) -> list[str]:
    lines: list[str] = []
    for agent_name, step_name in AGENT_LINES:
        row = latest_by_step.get(step_name)
        if row and str(row.get("status")) == "ok":
            done = "done"
        elif row and str(row.get("status")) == "error":
            done = "error"
        else:
            done = "not_executed"
        next_task = NEXT_ACTIONS[agent_name]
        lines.append(f"- {agent_name}: {done} -> {next_task}")
    return lines


def hourly_report_markdown(
    *,
    hour_label: str,
    run_dir: Path | None,
    result: CycleResult,
) -> str:
    if not run_dir:
        return (
            f"- Hour: {hour_label}\n"
            f"- Run ID: N/A\n"
            f"- Agent 1 (Orchestrator): not_executed -> monitor step SLAs, retries, and hourly governance report\n"
            f"- Agent 2 (FGV Collector): not_executed -> expand source indexing by exam/caderno granularity\n"
            f"- Agent 3 (Question Parser): not_executed -> improve boundary segmentation on hard transitions\n"
            f"- Agent 4 (QA & Consistency): not_executed -> increase anomaly checks and human spot-audit sampling\n"
            f"- Agent 5 (Legal Article Miner): not_executed -> normalize diploma/article mapping and incidence quality\n"
            f"- Agent 6 (Editorial Voice): not_executed -> increase style consistency and connector diversity\n"
            f"- Agent 7 (Product Composer): not_executed -> broaden per-subject product coverage and visual polish\n"
            f"- Agent 8 (Growth Intelligence): not_executed -> refine creative matrix and conversion hypotheses\n"
            f"- KPIs: questions=0 | qa_approved=0.00% | unique_articles=0 | docx_packs=0 | pdf_packs=0\n"
            f"- Errors/retries: skipped={result.skipped} | retries={result.retries_used} | timeout={result.timed_out}\n"
            f"- Artifacts generated (paths): none\n"
        )

    manifest = read_json(run_dir / "manifest.json", {})
    run_id = manifest.get("run_id", run_dir.name)
    kpis = summarize_kpis(run_dir)
    audit = summarize_audit(run_dir)
    agent_lines = agent_status_lines(audit["latest_by_step"])
    errors = audit["errors"]
    error_str = "none" if not errors else "; ".join(errors[:8])

    artifacts = [
        run_dir / "manifest.json",
        run_dir / "reports" / "audit.jsonl",
        run_dir / "reports" / "qa_report.json",
        run_dir / "reports" / "article_incidence.json",
        run_dir / "reports" / "packs_manifest.json",
        run_dir / "reports" / "landing_brief.json",
        run_dir / "reports" / "style_profile_joao.json",
        run_dir / "reports" / "compliance_report.json",
    ]
    artifacts_text = "\n".join(f"  - {path}" for path in artifacts if path.exists())

    return (
        f"- Hour: {hour_label}\n"
        f"- Run ID: {run_id}\n"
        + "\n".join(agent_lines)
        + "\n"
        + (
            f"- KPIs: questions={kpis['questions']} | qa_approved={kpis['qa_approved_pct']:.2f}% | "
            f"unique_articles={kpis['unique_articles']} | docx_packs={kpis['docx_packs']} | "
            f"pdf_packs={kpis['pdf_packs']}\n"
        )
        + (
            f"- Errors/retries: retries={audit['retries'] + result.retries_used} | "
            f"timeout={result.timed_out} | errors={error_str}\n"
        )
        + "- Artifacts generated (paths):\n"
        + (artifacts_text or "  - none")
        + "\n"
    )


def run_subprocess(
    *,
    command: list[str],
    cwd: Path,
    log_path: Path,
    timeout_seconds: int,
) -> tuple[int, bool]:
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
            return_code = process.wait(timeout=timeout_seconds)
            return return_code, False
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=20)
            log_fh.write("\n[runner] Process timed out and was terminated.\n")
            return 124, True


def trigger_checkpoint(
    *,
    script_path: Path,
    project_root: Path,
    output_root: Path,
    hours: int,
    log_path: Path,
) -> tuple[bool, str]:
    if hours <= 0:
        return False, "checkpoint disabled"
    if not script_path.exists():
        return False, f"checkpoint script not found: {script_path}"

    command = [
        sys.executable,
        str(script_path),
        "--project-root",
        str(project_root),
        "--output-root",
        str(output_root),
        "--hours",
        str(hours),
    ]
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as log_fh:
        process = subprocess.run(
            command,
            cwd=project_root,
            text=True,
            capture_output=True,
            check=False,
        )
        if process.stdout:
            log_fh.write(process.stdout)
        if process.stderr:
            log_fh.write(process.stderr)
    if process.returncode != 0:
        return False, f"checkpoint exit={process.returncode}"
    return True, process.stdout.strip().splitlines()[0] if process.stdout.strip() else "checkpoint ok"


def build_mvp_command(
    *,
    base_command: list[str],
    input_pdfs: dict[str, Path],
    output_root: Path,
    pilot_size: int,
) -> list[str]:
    return [
        *base_command,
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
        str(pilot_size),
        "--dr-name",
        "Dr. Joao",
    ]


def run_cycle(
    *,
    cycle_index: int,
    project_root: Path,
    output_root: Path,
    cycles_dir: Path,
    base_command: list[str],
    input_pdfs: dict[str, Path],
    pilot_size: int,
    max_retries: int,
    timeout_seconds: int,
) -> CycleResult:
    started = datetime.now()
    cycle_tag = f"cycle_{cycle_index:03d}"
    cycle_dir = cycles_dir / cycle_tag
    cycle_dir.mkdir(parents=True, exist_ok=True)

    test_exit, _ = run_subprocess(
        command=[sys.executable, "-m", "pytest", "-q"],
        cwd=project_root,
        log_path=cycle_dir / "tests.log",
        timeout_seconds=900,
    )

    retries_used = 0
    mvp_exit = 1
    timed_out = False
    for attempt in range(max_retries + 1):
        if attempt > 0:
            retries_used += 1
        mvp_command = build_mvp_command(
            base_command=base_command,
            input_pdfs=input_pdfs,
            output_root=output_root,
            pilot_size=pilot_size,
        )
        mvp_exit, timed_out = run_subprocess(
            command=mvp_command,
            cwd=project_root,
            log_path=cycle_dir / f"mvp_attempt_{attempt + 1}.log",
            timeout_seconds=timeout_seconds,
        )
        if mvp_exit == 0 and not timed_out:
            break

    run_dir = get_latest_run_dir(output_root=output_root, started_after=started)
    finished = datetime.now()
    return CycleResult(
        cycle_index=cycle_index,
        started_at=started,
        finished_at=finished,
        pilot_size=pilot_size,
        test_exit=test_exit,
        mvp_exit=mvp_exit,
        retries_used=retries_used,
        timed_out=timed_out,
        run_dir=run_dir,
    )


def write_cycle_jsonl(path: Path, result: CycleResult) -> None:
    payload = {
        "cycle": result.cycle_index,
        "timestamp_start": result.started_at.isoformat(timespec="seconds"),
        "timestamp_end": result.finished_at.isoformat(timespec="seconds"),
        "pilot_size": result.pilot_size,
        "tests_exit": result.test_exit,
        "mvp_exit": result.mvp_exit,
        "retries_used": result.retries_used,
        "timed_out": result.timed_out,
        "run_dir": str(result.run_dir) if result.run_dir else "",
        "elapsed_seconds": round(result.elapsed_seconds, 2),
        "skipped": result.skipped,
        "skip_reason": result.skip_reason,
    }
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(payload, ensure_ascii=False) + "\n")


def append_rollup(rollup_path: Path, report_text: str) -> None:
    rollup_path.parent.mkdir(parents=True, exist_ok=True)
    with rollup_path.open("a", encoding="utf-8") as fh:
        fh.write(report_text + "\n")


def write_hourly_report(run_dir: Path | None, hour_stamp: str, report_text: str) -> None:
    if not run_dir:
        return
    reports_dir = run_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    target = reports_dir / f"hourly_report_{hour_stamp}.md"
    target.write_text(report_text, encoding="utf-8")


def log(master_log: Path, message: str) -> None:
    line = f"[{datetime.now().isoformat(timespec='seconds')}] {message}"
    with master_log.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    safe_line = line.encode(encoding, errors="replace").decode(encoding, errors="replace")
    print(safe_line, flush=True)


def main() -> None:
    args = parse_args()
    project_root = Path(args.project_root).expanduser().resolve()
    output_root = (project_root / args.output_root).resolve()
    output_root.mkdir(parents=True, exist_ok=True)

    tz = ZoneInfo(args.timezone)
    end_at = parse_end_at(args.end_at, tz)
    if end_at <= now_tz(tz):
        raise RuntimeError("End time is in the past. Provide a future --end-at.")

    input_pdfs = resolve_input_pdfs(project_root)
    base_command = detect_cli_command(project_root)
    checkpoint_script = (project_root / args.checkpoint_script).resolve()

    loop_dir = create_loop_dir(output_root)
    cycles_dir = loop_dir / "cycles"
    summary_jsonl = loop_dir / "summary.jsonl"
    summary_md = loop_dir / "summary.md"
    status_json = loop_dir / "status.json"
    master_log = loop_dir / "master.log"
    rollup = output_root / "hourly_rollup.md"

    summary_md.write_text("# Mister Law Hourly Loop\n\n", encoding="utf-8")
    log(master_log, f"Loop started. project={project_root} end_at={end_at.isoformat()}")
    log(master_log, f"CLI command detected: {' '.join(base_command)}")
    log(
        master_log,
        (
            "Input PDFs: "
            f"oab={input_pdfs['oab']} | tcc={input_pdfs['tcc']} | "
            f"legal_dict={input_pdfs['legal_dict']} | pt_dict={input_pdfs['pt_dict']}"
        ),
    )

    cycle = 1
    skip_next = False
    while now_tz(tz) < end_at:
        if args.max_cycles and cycle > args.max_cycles:
            break

        cycle_started_at = now_tz(tz)
        pilot = min(args.pilot_base + ((cycle - 1) % 6) * args.pilot_step, args.pilot_max)
        if skip_next:
            result = CycleResult(
                cycle_index=cycle,
                started_at=cycle_started_at,
                finished_at=now_tz(tz),
                pilot_size=pilot,
                test_exit=0,
                mvp_exit=0,
                retries_used=0,
                timed_out=False,
                run_dir=None,
                skipped=True,
                skip_reason="Previous cycle exceeded 55 minutes.",
            )
            skip_next = False
            log(master_log, f"[cycle_{cycle:03d}] skipped due to previous long execution.")
        else:
            log(master_log, f"[cycle_{cycle:03d}] starting with pilot_size={pilot}")
            result = run_cycle(
                cycle_index=cycle,
                project_root=project_root,
                output_root=output_root,
                cycles_dir=cycles_dir,
                base_command=base_command,
                input_pdfs=input_pdfs,
                pilot_size=pilot,
                max_retries=args.max_retries,
                timeout_seconds=args.timeout_seconds,
            )
            log(
                master_log,
                (
                    f"[cycle_{cycle:03d}] finished elapsed={result.elapsed_seconds:.2f}s "
                    f"test_exit={result.test_exit} mvp_exit={result.mvp_exit} retries={result.retries_used}"
                ),
            )

        write_cycle_jsonl(summary_jsonl, result)
        hour_stamp = result.started_at.strftime("%Y%m%d_%H")
        report_text = hourly_report_markdown(hour_label=hour_stamp, run_dir=result.run_dir, result=result)
        write_hourly_report(result.run_dir, hour_stamp, report_text)
        append_rollup(rollup, report_text)
        with summary_md.open("a", encoding="utf-8") as fh:
            fh.write(f"## cycle_{cycle:03d}\n")
            fh.write(f"- start: {result.started_at.isoformat(timespec='seconds')}\n")
            fh.write(f"- end: {result.finished_at.isoformat(timespec='seconds')}\n")
            fh.write(f"- pilot_size: {result.pilot_size}\n")
            fh.write(f"- tests_exit: {result.test_exit}\n")
            fh.write(f"- mvp_exit: {result.mvp_exit}\n")
            fh.write(f"- retries_used: {result.retries_used}\n")
            fh.write(f"- timed_out: {result.timed_out}\n")
            fh.write(f"- skipped: {result.skipped}\n")
            if result.skip_reason:
                fh.write(f"- skip_reason: {result.skip_reason}\n")
            fh.write(f"- run_dir: {result.run_dir or 'N/A'}\n\n")

        if result.elapsed_seconds > 55 * 60:
            skip_next = True
            log(master_log, f"[cycle_{cycle:03d}] exceeded 55 minutes; next cycle will be skipped.")

        if args.checkpoint_hours > 0 and (cycle % args.checkpoint_hours == 0):
            ok, details = trigger_checkpoint(
                script_path=checkpoint_script,
                project_root=project_root,
                output_root=output_root,
                hours=args.checkpoint_hours,
                log_path=loop_dir / "checkpoints.log",
            )
            log(master_log, f"[cycle_{cycle:03d}] checkpoint_12h triggered: ok={ok} details={details}")

        status_payload = {
            "now": now_tz(tz).isoformat(timespec="seconds"),
            "end_at": end_at.isoformat(timespec="seconds"),
            "cycle": cycle,
            "loop_dir": str(loop_dir),
            "last_run_dir": str(result.run_dir) if result.run_dir else "",
            "sleeping": True,
        }
        status_json.write_text(json.dumps(status_payload, ensure_ascii=False, indent=2), encoding="utf-8")

        if args.max_cycles and cycle >= args.max_cycles:
            break

        next_tick = cycle_started_at + timedelta(hours=1)
        while now_tz(tz) < next_tick and now_tz(tz) < end_at:
            time.sleep(max(1, args.sleep_seconds))
        cycle += 1

    final_payload = {
        "finished_at": now_tz(tz).isoformat(timespec="seconds"),
        "end_at": end_at.isoformat(timespec="seconds"),
        "loop_dir": str(loop_dir),
        "summary_jsonl": str(summary_jsonl),
        "summary_md": str(summary_md),
        "hourly_rollup": str(rollup),
    }
    (loop_dir / "final_status.json").write_text(
        json.dumps(final_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    if args.checkpoint_hours > 0:
        ok, details = trigger_checkpoint(
            script_path=checkpoint_script,
            project_root=project_root,
            output_root=output_root,
            hours=args.checkpoint_hours,
            log_path=loop_dir / "checkpoints.log",
        )
        log(master_log, f"[final] checkpoint_12h triggered: ok={ok} details={details}")

    final_report = (
        "## FINAL PERIOD REPORT\n"
        f"- finished_at: {final_payload['finished_at']}\n"
        f"- loop_dir: {final_payload['loop_dir']}\n"
        f"- summary_jsonl: {final_payload['summary_jsonl']}\n"
        f"- summary_md: {final_payload['summary_md']}\n"
        f"- hourly_rollup: {final_payload['hourly_rollup']}\n"
    )
    append_rollup(rollup, final_report)
    log(master_log, "Loop finished.")


if __name__ == "__main__":
    main()
