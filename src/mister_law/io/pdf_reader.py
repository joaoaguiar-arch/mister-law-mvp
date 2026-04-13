from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from mister_law.config import PDFReadConfig
from mister_law.models import PageText, TextSpan


class PDFBackend(Protocol):
    name: str

    def read(self, pdf_path: Path) -> list[PageText]:
        ...


@dataclass(slots=True)
class _PyMuPDFBackend:
    name: str = "pymupdf"

    def read(self, pdf_path: Path) -> list[PageText]:
        import fitz

        pages: list[PageText] = []
        with fitz.open(pdf_path) as doc:
            for idx, page in enumerate(doc, start=1):
                text = page.get_text("text") or ""
                spans: list[TextSpan] = []
                blocks = page.get_text("dict").get("blocks", [])
                for block in blocks:
                    for line in block.get("lines", []):
                        for span in line.get("spans", []):
                            span_text = (span.get("text") or "").strip()
                            if not span_text:
                                continue
                            bbox = span.get("bbox")
                            span_bbox = tuple(bbox) if bbox else None
                            spans.append(
                                TextSpan(
                                    text=span_text,
                                    page_number=idx,
                                    source=self.name,
                                    bbox=span_bbox,
                                    font_size=float(span.get("size", 0.0)),
                                )
                            )
                pages.append(
                    PageText(
                        page_number=idx,
                        raw_text=text,
                        source=self.name,
                        spans=spans,
                    )
                )
        return pages


@dataclass(slots=True)
class _PDFPlumberBackend:
    name: str = "pdfplumber"

    def read(self, pdf_path: Path) -> list[PageText]:
        import pdfplumber

        pages: list[PageText] = []
        with pdfplumber.open(pdf_path) as doc:
            for idx, page in enumerate(doc.pages, start=1):
                text = page.extract_text() or ""
                spans: list[TextSpan] = []
                words = page.extract_words() or []
                for word in words:
                    word_text = (word.get("text") or "").strip()
                    if not word_text:
                        continue
                    spans.append(
                        TextSpan(
                            text=word_text,
                            page_number=idx,
                            source=self.name,
                            bbox=(
                                float(word.get("x0", 0.0)),
                                float(word.get("top", 0.0)),
                                float(word.get("x1", 0.0)),
                                float(word.get("bottom", 0.0)),
                            ),
                        )
                    )
                pages.append(
                    PageText(
                        page_number=idx,
                        raw_text=text,
                        source=self.name,
                        spans=spans,
                    )
                )
        return pages


@dataclass(slots=True)
class _PyPDFBackend:
    name: str = "pypdf"

    def read(self, pdf_path: Path) -> list[PageText]:
        from pypdf import PdfReader

        reader = PdfReader(str(pdf_path))
        pages: list[PageText] = []
        for idx, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            pages.append(
                PageText(page_number=idx, raw_text=text, source=self.name, spans=[])
            )
        return pages


BACKEND_FACTORY: dict[str, type[PDFBackend]] = {
    "pymupdf": _PyMuPDFBackend,
    "pdfplumber": _PDFPlumberBackend,
    "pypdf": _PyPDFBackend,
}


class PDFReader:
    def __init__(self, config: PDFReadConfig) -> None:
        self.config = config

    def read(self, pdf_path: str | Path) -> list[PageText]:
        path = Path(pdf_path).expanduser().resolve()
        if not path.exists():
            raise FileNotFoundError(f"PDF não encontrado: {path}")

        errors: list[str] = []
        for backend_name in self.config.preferred_backends:
            backend_type = BACKEND_FACTORY.get(backend_name)
            if not backend_type:
                continue
            try:
                backend = backend_type()
                pages = backend.read(path)
                if self._is_quality_acceptable(pages):
                    return pages
                errors.append(
                    f"{backend_name}: extração fraca (menos de {self.config.minimum_chars_per_page} chars/página)"
                )
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{backend_name}: {exc}")
        joined = " | ".join(errors) if errors else "nenhum backend disponível"
        raise RuntimeError(f"Falha na leitura de PDF. Detalhes: {joined}")

    def _is_quality_acceptable(self, pages: list[PageText]) -> bool:
        if not pages:
            return False
        non_empty = 0
        for page in pages:
            if len(page.raw_text.strip()) >= self.config.minimum_chars_per_page:
                non_empty += 1
        return non_empty >= max(1, int(len(pages) * 0.4))
