from __future__ import annotations

import re
from dataclasses import dataclass, field

from mister_law.ai.fallback import LLMFallback, NoOpFallback
from mister_law.classification import classify_area, extract_article_reference
from mister_law.config import DetectionConfig
from mister_law.models import PageText, QuestionRecord


def _normalize_line(line: str) -> str:
    return " ".join(line.split()).strip()


def _looks_like_question_start(line: str) -> bool:
    lowered = line.casefold()
    if lowered.startswith("questão ") or lowered.startswith("questao "):
        return True
    token = line.split(" ", 1)[0] if line else ""
    if token.rstrip(".)-").isdigit() and len(line) > 12:
        return True
    return False


def _extract_alternative_marker(line: str, valid_alts: tuple[str, ...]) -> tuple[str, str] | None:
    stripped = line.lstrip()
    if len(stripped) < 2:
        return None
    first = stripped[0].upper()
    if first not in valid_alts:
        return None
    if stripped[1] in ").:- ":
        content = stripped[2:].strip()
        return first, content
    if len(stripped) > 2 and stripped[1] == " ":
        return first, stripped[2:].strip()
    return None


def _contains_gabarito_marker(line: str) -> bool:
    lowered = line.casefold()
    return "gabarito" in lowered or "otirabag" in lowered


def _extract_answer_letter(line: str, valid_alts: tuple[str, ...]) -> str:
    tokens = re.split(r"[^A-Za-z]", line.upper())
    for token in tokens:
        if token in valid_alts:
            return token
    return ""


@dataclass(slots=True)
class _QuestionBuilder:
    page_start: int
    page_end: int
    statement_parts: list[str] = field(default_factory=list)
    alternatives: dict[str, list[str]] = field(
        default_factory=lambda: {"A": [], "B": [], "C": [], "D": [], "E": []}
    )
    commentary_parts: list[str] = field(default_factory=list)
    gabarito: str = ""
    mode: str = "statement"

    def append_line(self, text: str) -> None:
        if self.mode == "commentary":
            self.commentary_parts.append(text)
            return
        if self.mode in self.alternatives:
            self.alternatives[self.mode].append(text)
            return
        self.statement_parts.append(text)

    def set_mode(self, mode: str) -> None:
        self.mode = mode

    def build(self) -> QuestionRecord:
        alt = {k: " ".join(v).strip() for k, v in self.alternatives.items()}
        statement = " ".join(self.statement_parts).strip()
        commentary = " ".join(self.commentary_parts).strip()
        full_text = " ".join([statement, commentary, *alt.values()])
        return QuestionRecord(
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
            page_start=self.page_start,
            page_end=self.page_end,
        )


class QuestionDetector:
    def __init__(
        self,
        config: DetectionConfig,
        llm_fallback: LLMFallback | None = None,
    ) -> None:
        self.config = config
        self.llm_fallback = llm_fallback or NoOpFallback()

    def detect(self, pages: list[PageText]) -> list[QuestionRecord]:
        lines: list[tuple[int, str]] = []
        for page in pages:
            for raw_line in page.raw_text.splitlines():
                line = _normalize_line(raw_line)
                if line:
                    lines.append((page.page_number, line))

        records: list[QuestionRecord] = []
        current: _QuestionBuilder | None = None

        for page_number, line in lines:
            if _looks_like_question_start(line):
                if current:
                    candidate = self._finalize(current)
                    if candidate:
                        records.append(candidate)
                current = _QuestionBuilder(page_start=page_number, page_end=page_number)
                current.append_line(line)
                continue

            if not current:
                continue

            current.page_end = page_number

            marker = _extract_alternative_marker(line, self.config.valid_alternatives)
            if marker:
                alternative, content = marker
                current.set_mode(alternative)
                if content:
                    current.append_line(content)
                continue

            if _contains_gabarito_marker(line):
                answer = _extract_answer_letter(line, self.config.valid_alternatives)
                if answer:
                    current.gabarito = answer
                current.set_mode("commentary")
                current.append_line(line)
                continue

            lowered = line.casefold()
            if any(marker in lowered for marker in self.config.commentary_markers):
                current.set_mode("commentary")
                current.append_line(line)
                continue

            current.append_line(line)

        if current:
            candidate = self._finalize(current)
            if candidate:
                records.append(candidate)

        return records

    def _finalize(self, builder: _QuestionBuilder) -> QuestionRecord | None:
        candidate = builder.build()
        if self._is_valid(candidate):
            candidate.confidence = self._confidence(candidate)
            return candidate

        raw_block = self._to_raw_block(candidate)
        repaired = self.llm_fallback.repair(raw_block)
        if repaired and self._is_valid(repaired):
            repaired.confidence = self._confidence(repaired)
            return repaired
        return None

    def _is_valid(self, record: QuestionRecord) -> bool:
        if len(record.enunciado) < self.config.minimum_statement_chars:
            return False
        alternatives = [record.A, record.B, record.C, record.D, record.E]
        if self.config.require_all_alternatives and any(not alt.strip() for alt in alternatives):
            return False
        return True

    def _confidence(self, record: QuestionRecord) -> float:
        score = 0.0
        if len(record.enunciado) >= self.config.minimum_statement_chars:
            score += 0.35
        if all(getattr(record, alt).strip() for alt in self.config.valid_alternatives):
            score += 0.45
        if record.gabarito:
            score += 0.1
        if record.comentario:
            score += 0.1
        return min(score, 1.0)

    @staticmethod
    def _to_raw_block(record: QuestionRecord) -> str:
        return (
            f"ENUNCIADO:\n{record.enunciado}\n\n"
            f"A) {record.A}\nB) {record.B}\nC) {record.C}\nD) {record.D}\nE) {record.E}\n\n"
            f"GABARITO: {record.gabarito}\nCOMENTARIO: {record.comentario}"
        )
