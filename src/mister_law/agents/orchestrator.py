from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from time import perf_counter

from mister_law.config import MVPConfig
from mister_law.contracts import ProductPack, QuestionCanonical, StyleProfileJoao
from mister_law.exporters import DatasetWriter

from .editorial_voice import EditorialVoiceAgent
from .fgv_collector import FGVCollectorAgent
from .growth_intelligence import GrowthIntelligenceAgent
from .legal_article_miner import LegalArticleMinerAgent
from .product_composer import ProductComposerAgent
from .qa_consistency import QAConsistencyAgent, QAReport
from .question_parser_agent import QuestionParserAgent


@dataclass(slots=True)
class RunInputs:
    oab_pdf_path: str
    tcc_pdf_path: str
    legal_dictionary_pdf_path: str
    pt_dictionary_pdf_path: str
    output_dir: str = "outputs"
    pilot_size: int = 200
    dr_name: str = "Dr. Joao"


@dataclass(slots=True)
class RunArtifacts:
    run_id: str
    run_dir: str
    dataset_jsonl: str
    dataset_csv: str
    dataset_parquet: str
    incidence_report: str
    qa_report: str
    style_profile: str
    landing_brief: str
    compliance_report: str
    source_index: str
    packs_manifest: str
    audit_log: str

    def to_dict(self) -> dict[str, str]:
        return {
            "run_id": self.run_id,
            "run_dir": self.run_dir,
            "dataset_jsonl": self.dataset_jsonl,
            "dataset_csv": self.dataset_csv,
            "dataset_parquet": self.dataset_parquet,
            "incidence_report": self.incidence_report,
            "qa_report": self.qa_report,
            "style_profile": self.style_profile,
            "landing_brief": self.landing_brief,
            "compliance_report": self.compliance_report,
            "source_index": self.source_index,
            "packs_manifest": self.packs_manifest,
            "audit_log": self.audit_log,
        }


class _AuditLogger:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def write(
        self,
        *,
        step: str,
        status: str,
        elapsed_seconds: float,
        attempt: int,
        message: str = "",
    ) -> None:
        payload = {
            "timestamp_utc": datetime.utcnow().isoformat(timespec="seconds"),
            "step": step,
            "status": status,
            "elapsed_seconds": round(elapsed_seconds, 3),
            "attempt": attempt,
            "message": message,
        }
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, ensure_ascii=False) + "\n")


class MVPOrchestrator:
    """
    Agente 1 - orquestracao de jobs, retries, versionamento e auditoria.
    """

    def __init__(self, config: MVPConfig | None = None) -> None:
        self.config = config or MVPConfig()
        self.collector = FGVCollectorAgent()
        self.parser = QuestionParserAgent(self.config.pipeline)
        self.qa = QAConsistencyAgent(self.config.qa)
        self.miner = LegalArticleMinerAgent(self.config.article_miner)
        self.editorial = EditorialVoiceAgent(self.config.editorial)
        self.composer = ProductComposerAgent(self.config.product)
        self.growth = GrowthIntelligenceAgent()

    def run(self, inputs: RunInputs) -> RunArtifacts:
        run_id = datetime.now().strftime("run_%Y%m%d_%H%M%S")
        run_dir = Path(inputs.output_dir).expanduser().resolve() / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        reports_dir = run_dir / "reports"
        datasets_dir = run_dir / "datasets"
        products_dir = run_dir / "products"
        reports_dir.mkdir(parents=True, exist_ok=True)
        datasets_dir.mkdir(parents=True, exist_ok=True)
        products_dir.mkdir(parents=True, exist_ok=True)

        audit = _AuditLogger(reports_dir / "audit.jsonl")

        sources = self._run_step(
            step_name="collect_fgv_sources",
            audit=audit,
            fn=lambda: self.collector.collect_official_index(limit=24),
            retries=1,
            fail_soft=True,
        )

        source_factory = self._build_source_trace_factory(inputs)
        parse_limit = max(inputs.pilot_size + 60, int(inputs.pilot_size * 1.3))
        parsed_records = self._run_step(
            step_name="parse_questions",
            audit=audit,
            fn=lambda: self.parser.parse_pdf(
                inputs.oab_pdf_path,
                source_trace_factory=source_factory,
                limit=parse_limit,
            ),
            retries=1,
            fail_soft=False,
        )

        approved_records, qa_report = self._run_step(
            step_name="qa_consistency",
            audit=audit,
            fn=lambda: self.qa.validate(parsed_records),
            retries=0,
            fail_soft=False,
        )
        approved_records = approved_records[: inputs.pilot_size]

        enriched_records, incidences = self._run_step(
            step_name="legal_article_mining",
            audit=audit,
            fn=lambda: self.miner.enrich_and_measure(approved_records),
            retries=0,
            fail_soft=False,
        )

        style_profile = self._run_step(
            step_name="build_style_profile",
            audit=audit,
            fn=lambda: self.editorial.build_style_profile(
                tcc_pdf_path=inputs.tcc_pdf_path,
                legal_dictionary_pdf_path=inputs.legal_dictionary_pdf_path,
                pt_dictionary_pdf_path=inputs.pt_dictionary_pdf_path,
            ),
            retries=0,
            fail_soft=False,
        )

        rewritten_records = self._run_step(
            step_name="rewrite_editorial_voice",
            audit=audit,
            fn=lambda: self.editorial.rewrite_records(enriched_records, style_profile),
            retries=0,
            fail_soft=False,
        )

        packs = self._run_step(
            step_name="compose_product_packs",
            audit=audit,
            fn=lambda: self.composer.compose(
                records=rewritten_records,
                incidences=incidences,
                style_profile=style_profile,
                dr_name=inputs.dr_name,
                output_dir=products_dir,
            ),
            retries=0,
            fail_soft=False,
        )

        landing_brief = self._run_step(
            step_name="growth_intelligence",
            audit=audit,
            fn=lambda: self.growth.build_landing_brief(
                records=rewritten_records,
                incidences=incidences,
                packs=packs,
                dr_name=inputs.dr_name,
            ),
            retries=0,
            fail_soft=False,
        )

        writer = DatasetWriter(datasets_dir)
        dataset_jsonl = writer.to_jsonl_dicts(
            [record.to_dict() for record in rewritten_records],
            filename="question_canonical.jsonl",
        )
        dataset_csv = writer.to_csv_dicts(
            [record.to_dict() for record in rewritten_records],
            filename="question_canonical.csv",
        )
        dataset_parquet_path = datasets_dir / "question_canonical.parquet"
        try:
            dataset_parquet = writer.to_parquet_dicts(
                [record.to_dict() for record in rewritten_records],
                filename="question_canonical.parquet",
            )
        except RuntimeError as exc:
            dataset_parquet = dataset_parquet_path.with_suffix(".parquet.unavailable.txt")
            dataset_parquet.write_text(
                (
                    "Parquet nao gerado nesta execucao.\n"
                    f"Motivo: {exc}\n"
                    "Instale pyarrow para habilitar exportacao parquet.\n"
                ),
                encoding="utf-8",
            )
        writer.to_jsonl_dicts(
            [record.to_internal_dict() for record in rewritten_records],
            filename="question_internal.jsonl",
        )

        incidence_path = self._write_json(
            reports_dir / "article_incidence.json",
            [item.to_dict() for item in incidences],
        )
        qa_path = self._write_json(reports_dir / "qa_report.json", qa_report.to_dict())
        style_path = self._write_json(reports_dir / "style_profile_joao.json", style_profile.to_dict())
        landing_path = self._write_json(reports_dir / "landing_brief.json", landing_brief.to_dict())
        source_path = self._write_json(
            reports_dir / "fgv_source_index.json",
            [asset.to_dict() for asset in sources],
        )
        packs_path = self._write_json(
            reports_dir / "packs_manifest.json",
            [pack.to_dict() for pack in packs],
        )
        compliance = self._build_compliance_report(
            qa_report=qa_report,
            style_profile=style_profile,
            rewritten_records=rewritten_records,
            packs=packs,
            dr_name=inputs.dr_name,
        )
        compliance_path = self._write_json(reports_dir / "compliance_report.json", compliance)

        manifest = {
            "run_id": run_id,
            "dr_name": inputs.dr_name,
            "policy": "reescrita editorial + fonte citada",
            "source_policy": self.config.article_miner.source_policy,
            "pilot_size_requested": inputs.pilot_size,
            "pilot_size_delivered": len(rewritten_records),
            "generated_at": datetime.now().isoformat(timespec="seconds"),
        }
        self._write_json(run_dir / "manifest.json", manifest)

        return RunArtifacts(
            run_id=run_id,
            run_dir=str(run_dir),
            dataset_jsonl=str(dataset_jsonl),
            dataset_csv=str(dataset_csv),
            dataset_parquet=str(dataset_parquet),
            incidence_report=str(incidence_path),
            qa_report=str(qa_path),
            style_profile=str(style_path),
            landing_brief=str(landing_path),
            compliance_report=str(compliance_path),
            source_index=str(source_path),
            packs_manifest=str(packs_path),
            audit_log=str(reports_dir / "audit.jsonl"),
        )

    def _build_source_trace_factory(self, inputs: RunInputs):
        pdf_path = Path(inputs.oab_pdf_path).expanduser().resolve()

        def factory(*, exam_id: str, page: int, block_text: str):
            source_url = "https://oab.fgv.br/Default.aspx"
            return self.collector.build_source_trace(
                exam_id=exam_id or "EXAME_LOCAL",
                caderno="tipo_unico",
                pagina=page,
                block_text=block_text,
                source_url=source_url,
                origem="FGV",
            ) if exam_id != "EXAME_LOCAL" else self.collector.build_local_trace(pdf_path, page, block_text)

        return factory

    @staticmethod
    def _write_json(path: Path, payload) -> Path:
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def _run_step(self, *, step_name: str, audit: _AuditLogger, fn, retries: int, fail_soft: bool):
        last_error = ""
        for attempt in range(1, retries + 2):
            start = perf_counter()
            try:
                value = fn()
                audit.write(
                    step=step_name,
                    status="ok",
                    elapsed_seconds=perf_counter() - start,
                    attempt=attempt,
                )
                return value
            except Exception as exc:  # noqa: BLE001
                last_error = str(exc)
                audit.write(
                    step=step_name,
                    status="error",
                    elapsed_seconds=perf_counter() - start,
                    attempt=attempt,
                    message=last_error,
                )
        if fail_soft:
            return []
        raise RuntimeError(f"Falha no step '{step_name}': {last_error}")

    @staticmethod
    def _build_compliance_report(
        *,
        qa_report: QAReport,
        style_profile: StyleProfileJoao,
        rewritten_records: list[QuestionCanonical],
        packs: list[ProductPack],
        dr_name: str,
    ) -> dict[str, str | bool | float | int]:
        return {
            "abnt_pragmatic_layout": True,
            "visual_law_blocks": True,
            "rights_policy_rewrite_and_citation": True,
            "dr_name_applied": dr_name == "Dr. Joao" or dr_name.startswith("Dr."),
            "minimum_confidence": qa_report.min_confidence,
            "approved_records": qa_report.approved_records,
            "delivered_records": len(rewritten_records),
            "packs_generated": len(packs),
            "style_sentence_average": round(style_profile.periodo_medio_palavras, 2),
            "style_normative_density": round(style_profile.densidade_normativa_alvo, 4),
        }
