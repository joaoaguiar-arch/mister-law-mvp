from __future__ import annotations

import re
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from mister_law.classification import classify_area, extract_article_reference
from mister_law.config import PipelineConfig
from mister_law.contracts import QuestionCanonical, SourceTrace
from mister_law.io import PDFReader
from mister_law.preprocess import clean_page

START_EXAM_RE = re.compile(r"\(OAB\/Exame[^)]*\)", flags=re.IGNORECASE)
ALT_RE = re.compile(r"^\(?([A-D])\)\s*(.+)?$")
COMMENT_ALT_RE = re.compile(r"^([A-D])\s*:\s*(.+)?$", flags=re.IGNORECASE)
COMMENTARY_START_RE = re.compile(
    r"^(?:"
    r"[A-D](?:\s*,\s*[A-D])*(?:\s*e\s*[A-D])?\s*:\s*(?:correta|incorreta|corretas|incorretas)"
    r"|nos termos\b|de acordo com\b|trata-se\b|al[eé]m dos coment[áa]rios\b"
    r"|a despeito\b|portanto\b|assim\b|logo\b"
    r")",
    flags=re.IGNORECASE,
)
GABARITO_RE = re.compile(
    r"(?:gabarito|otirabag)[^\nA-D]*[\"“”']?\s*([A-D])\s*[\"“”']?|[\"“”']\s*([A-D])\s*[\"“”']\s*otirabag",
    flags=re.IGNORECASE,
)
STATEMENT_HINT_RE = re.compile(r"\bassinale\b|\bafirmativa\b|\balternativa\b", flags=re.IGNORECASE)
UPPER_HEADING_RE = re.compile(r"^[A-Z0-9ÁÉÍÓÚÂÊÔÃÕÇ\s\.\-]{8,}$")
NOISE_LINE_RE = re.compile(r"^(?:sc|gabarito)$", flags=re.IGNORECASE)


def _normalize_line(text: str) -> str:
    cleaned = " ".join(text.replace("\x00", "").split()).strip()
    return cleaned


@dataclass(slots=True)
class _CanonicalBuilder:
    page_start: int
    page_end: int
    exam_id: str = "EXAME_LOCAL"
    statement: list[str] = field(default_factory=list)
    alternatives: dict[str, list[str]] = field(
        default_factory=lambda: {"A": [], "B": [], "C": [], "D": [], "E": []}
    )
    commentary: list[str] = field(default_factory=list)
    mode: str = "statement"
    gabarito: str = ""

    def append(self, text: str) -> None:
        if self.mode == "commentary":
            self.commentary.append(text)
            return
        if self.mode in self.alternatives:
            self.alternatives[self.mode].append(text)
            return
        self.statement.append(text)

    def to_record(self, source_trace: SourceTrace | None = None) -> QuestionCanonical:
        statement = " ".join(self.statement).strip()
        commentary = " ".join(self.commentary).strip()
        alt = {key: " ".join(value).strip() for key, value in self.alternatives.items()}
        full_text = " ".join([statement, commentary, alt["A"], alt["B"], alt["C"], alt["D"]])
        return QuestionCanonical(
            enunciado=statement,
            A=alt["A"],
            B=alt["B"],
            C=alt["C"],
            D=alt["D"],
            E=alt["E"],
            gabarito=self.gabarito,
            comentario=commentary,
            area=classify_area(full_text),
            artigo=extract_article_reference(full_text),
            source_trace=source_trace,
        )


class QuestionParserAgent:
    """
    Agente 3 - reconstrucao editorial de questoes OAB (perfil A-D + E vazio).
    """

    def __init__(self, config: PipelineConfig) -> None:
        self.config = config
        self.reader = PDFReader(config.pdf)

    def parse_pdf(
        self,
        pdf_path: str | Path,
        *,
        source_trace_factory: Callable | None = None,
        limit: int | None = None,
    ) -> list[QuestionCanonical]:
        if limit:
            streamed = self._parse_pdf_streaming(
                pdf_path=pdf_path,
                source_trace_factory=source_trace_factory,
                limit=limit,
            )
            if streamed:
                return streamed
        pages = self.reader.read(pdf_path)
        cleaned = [clean_page(page, self.config.detection) for page in pages]
        records = self.parse_pages(cleaned, source_trace_factory=source_trace_factory, limit=limit)
        return records

    def parse_pages(
        self,
        pages: list,
        *,
        source_trace_factory: Callable | None = None,
        limit: int | None = None,
    ) -> list[QuestionCanonical]:
        lines: list[tuple[int, str]] = []
        for page in pages:
            for raw in page.raw_text.splitlines():
                line = _normalize_line(raw)
                if not line:
                    continue
                lines.append((page.page_number, line))

        records: list[QuestionCanonical] = []
        current: _CanonicalBuilder | None = None
        preface_buffer: deque[str] = deque(maxlen=3)

        for page_number, line in lines:
            if self._is_noise_line(line):
                continue
            tokens = self._tokenize_exam_markers(line)
            for token_type, token_value in tokens:
                if token_type == "start":
                    if current and self._is_builder_valid(current):
                        records.append(self._finalize_builder(current, source_trace_factory))
                    current = _CanonicalBuilder(page_start=page_number, page_end=page_number)
                    current.exam_id = token_value
                    self._inject_preface_into_statement(current, list(preface_buffer))
                    preface_buffer.clear()
                    if limit and len(records) >= limit:
                        return records
                    continue

                if current is None:
                    self._push_preface(preface_buffer, token_value)
                    if STATEMENT_HINT_RE.search(token_value):
                        current = _CanonicalBuilder(page_start=page_number, page_end=page_number)
                        current.page_end = page_number
                        self._inject_preface_into_statement(current, list(preface_buffer))
                        self._process_line(current, token_value)
                    continue

                if current.mode == "post_gabarito":
                    self._push_preface(preface_buffer, token_value)
                    continue

                current.page_end = page_number
                self._process_line(current, token_value)

            if limit and len(records) >= limit:
                return records

        if current and self._is_builder_valid(current):
            records.append(self._finalize_builder(current, source_trace_factory))

        if limit:
            return records[:limit]
        return records

    def _parse_pdf_streaming(
        self,
        *,
        pdf_path: str | Path,
        source_trace_factory: Callable | None,
        limit: int,
    ) -> list[QuestionCanonical]:
        try:
            import pdfplumber

            from mister_law.models import PageText
        except Exception:  # noqa: BLE001
            return []

        path = Path(pdf_path).expanduser().resolve()
        if not path.exists():
            return []

        records: list[QuestionCanonical] = []
        current: _CanonicalBuilder | None = None
        preface_buffer: deque[str] = deque(maxlen=3)
        with pdfplumber.open(path) as pdf:
            for page_number, page in enumerate(pdf.pages, start=1):
                text = page.extract_text() or ""
                page_obj = PageText(page_number=page_number, raw_text=text, source="pdfplumber")
                cleaned = clean_page(page_obj, self.config.detection)
                for raw in cleaned.raw_text.splitlines():
                    line = _normalize_line(raw)
                    if not line or self._is_noise_line(line):
                        continue
                    tokens = self._tokenize_exam_markers(line)
                    for token_type, token_value in tokens:
                        if token_type == "start":
                            if current and self._is_builder_valid(current):
                                records.append(self._finalize_builder(current, source_trace_factory))
                                if len(records) >= limit:
                                    return records[:limit]
                            current = _CanonicalBuilder(page_start=page_number, page_end=page_number)
                            current.exam_id = token_value
                            self._inject_preface_into_statement(current, list(preface_buffer))
                            preface_buffer.clear()
                            continue

                        if current is None:
                            self._push_preface(preface_buffer, token_value)
                            if STATEMENT_HINT_RE.search(token_value):
                                current = _CanonicalBuilder(page_start=page_number, page_end=page_number)
                                self._inject_preface_into_statement(current, list(preface_buffer))
                                self._process_line(current, token_value)
                            continue

                        if current.mode == "post_gabarito":
                            self._push_preface(preface_buffer, token_value)
                            continue

                        current.page_end = page_number
                        self._process_line(current, token_value)

                if len(records) >= limit:
                    return records[:limit]

        if current and self._is_builder_valid(current):
            records.append(self._finalize_builder(current, source_trace_factory))
        return records[:limit]

    @staticmethod
    def _tokenize_exam_markers(line: str) -> list[tuple[str, str]]:
        tokens: list[tuple[str, str]] = []
        start = 0
        for match in START_EXAM_RE.finditer(line):
            before = line[start : match.start()].strip(" |-")
            if before:
                tokens.append(("line", before))
            tokens.append(("start", match.group(0)))
            start = match.end()
        tail = line[start:].strip(" |-")
        if tail:
            tokens.append(("line", tail))
        if not tokens:
            tokens.append(("line", line))
        return tokens

    @staticmethod
    def _is_noise_line(line: str) -> bool:
        if NOISE_LINE_RE.match(line):
            return True
        if line.lower().startswith("sumário") or line.lower().startswith("sumario"):
            return True
        return False

    @staticmethod
    def _inject_preface_into_statement(builder: _CanonicalBuilder, preface_lines: list[str]) -> None:
        if not preface_lines:
            return
        for pre in preface_lines[-2:]:
            if pre and pre not in builder.statement:
                builder.statement.append(pre)

    @staticmethod
    def _push_preface(preface_buffer: deque[str], line: str) -> None:
        if not line:
            return
        lowered = line.casefold()
        if lowered.startswith("(") and ")" in lowered:
            return
        if ALT_RE.match(line) or COMMENT_ALT_RE.match(line) or COMMENTARY_START_RE.match(line):
            return
        if UPPER_HEADING_RE.match(line) and len(line.split()) <= 8:
            return
        if len(line) < 12:
            return
        preface_buffer.append(line)

    def _process_line(self, builder: _CanonicalBuilder, line: str) -> None:
        alt_match = ALT_RE.match(line)
        if alt_match:
            builder.mode = alt_match.group(1).upper()
            content = (alt_match.group(2) or "").strip()
            if content:
                builder.append(content)
            return

        comment_match = COMMENT_ALT_RE.match(line)
        if comment_match:
            builder.mode = "commentary"
            content = (comment_match.group(2) or "").strip()
            if content:
                builder.append(content)
            return

        gabarito_match = GABARITO_RE.search(line)
        if gabarito_match:
            letter = (gabarito_match.group(1) or gabarito_match.group(2) or "").upper()
            if letter in {"A", "B", "C", "D"}:
                builder.gabarito = letter
            builder.mode = "post_gabarito"
            return

        if builder.mode in {"A", "B", "C", "D"} and COMMENTARY_START_RE.match(line):
            builder.mode = "commentary"
            builder.append(line)
            return

        if builder.mode == "statement" and line.lower().startswith("sc "):
            return

        builder.append(line)

    def _is_builder_valid(self, builder: _CanonicalBuilder) -> bool:
        statement = " ".join(builder.statement).strip()
        if len(statement) < self.config.detection.minimum_statement_chars:
            return False
        needed = ["A", "B", "C", "D"]
        if any(not " ".join(builder.alternatives[key]).strip() for key in needed):
            return False
        if builder.gabarito not in {"A", "B", "C", "D"}:
            return False
        commentary = " ".join(builder.commentary).strip()
        if len(commentary) < 18:
            return False
        return True

    def _finalize_builder(
        self,
        builder: _CanonicalBuilder,
        source_trace_factory: Callable | None = None,
    ) -> QuestionCanonical:
        statement = " ".join(builder.statement).strip()
        trace = None
        if source_trace_factory:
            trace = source_trace_factory(
                exam_id=builder.exam_id,
                page=builder.page_start,
                block_text=statement,
            )
        record = builder.to_record(source_trace=trace)
        record.E = ""
        record.comentario = self._clean_commentary(record.comentario)
        record.confidence = self._compute_confidence(record)
        return record

    @staticmethod
    def _clean_commentary(commentary: str) -> str:
        text = re.sub(r"\s+", " ", commentary).strip()
        text = re.sub(r"[\"“”']?\s*[A-D]\s*[\"“”']?\s*otirabag", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\bSC\b", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s{2,}", " ", text).strip(" .;")
        return text

    @staticmethod
    def _contains_alt_leak(text: str) -> bool:
        lowered = text.casefold()
        return (
            "otirabag" in lowered
            or "incorreta." in lowered
            or "correta." in lowered
            or "nos termos do art." in lowered
        )

    @staticmethod
    def _compute_confidence(record: QuestionCanonical) -> float:
        score = 0.0
        statement = record.enunciado.strip()
        if len(statement) >= 90:
            score += 0.30
        if statement and statement[:1].isupper():
            score += 0.10
        if all([record.A, record.B, record.C, record.D]):
            score += 0.28
        if record.gabarito in {"A", "B", "C", "D"}:
            score += 0.16
        if len(record.comentario.strip()) >= 60:
            score += 0.16

        if any(
            QuestionParserAgent._contains_alt_leak(alt)
            for alt in [record.A, record.B, record.C, record.D]
        ):
            score -= 0.35
        if "otirabag" in record.comentario.casefold():
            score -= 0.2
        return round(max(0.0, min(score, 1.0)), 4)
