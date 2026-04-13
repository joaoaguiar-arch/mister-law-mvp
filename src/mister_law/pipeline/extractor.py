from __future__ import annotations

from pathlib import Path

from mister_law.ai import LLMFallback, NoOpFallback
from mister_law.config import PipelineConfig
from mister_law.detection import QuestionDetector
from mister_law.exporters import DatasetWriter
from mister_law.io import PDFReader
from mister_law.models import QuestionRecord
from mister_law.preprocess import clean_page


class ExtractionPipeline:
    """
    Pipeline editorial inicial:
    1) leitura robusta de PDF
    2) limpeza textual
    3) detecção/validação de questões
    4) exportação de dataset
    """

    def __init__(
        self,
        config: PipelineConfig | None = None,
        llm_fallback: LLMFallback | None = None,
    ) -> None:
        self.config = config or PipelineConfig()
        self.llm_fallback = llm_fallback or NoOpFallback()
        self.reader = PDFReader(self.config.pdf)
        self.detector = QuestionDetector(
            config=self.config.detection,
            llm_fallback=self.llm_fallback,
        )

    def extract(self, pdf_path: str | Path) -> list[QuestionRecord]:
        pages = self.reader.read(pdf_path)
        cleaned_pages = [clean_page(page, self.config.detection) for page in pages]
        records = self.detector.detect(cleaned_pages)
        return records

    def extract_to_dataset(
        self,
        pdf_path: str | Path,
        output_dir: str | Path,
    ) -> dict[str, Path | int]:
        records = self.extract(pdf_path)
        writer = DatasetWriter(output_dir)
        jsonl_path = writer.to_jsonl(records)
        csv_path = writer.to_csv(records)
        return {
            "records": len(records),
            "jsonl": jsonl_path,
            "csv": csv_path,
        }
