from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field

from mister_law.config import QAConfig
from mister_law.contracts import QuestionCanonical

ALT_COMMENTARY_LEAK_RE = re.compile(
    r"\b(?:correta|incorreta|corretas|incorretas)\b|\botirabag\b|\bnos termos do art\.",
    flags=re.IGNORECASE,
)
GENERIC_COMMENTARY_RE = re.compile(
    r"leitura tecnica indica|estrategia de prova|fonte: base oficial fgv",
    flags=re.IGNORECASE,
)


@dataclass(slots=True)
class QAReport:
    total_records: int
    approved_records: int
    rejected_records: int
    duplicate_records: int
    duplicate_ratio: float
    min_confidence: float
    reasons: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, int | float | dict[str, int]]:
        return {
            "total_records": self.total_records,
            "approved_records": self.approved_records,
            "rejected_records": self.rejected_records,
            "duplicate_records": self.duplicate_records,
            "duplicate_ratio": round(self.duplicate_ratio, 4),
            "min_confidence": self.min_confidence,
            "reasons": self.reasons,
        }


class QAConsistencyAgent:
    """
    Agente 4 - validacao estrutural, deduplicacao e score de consistencia.
    """

    def __init__(self, config: QAConfig) -> None:
        self.config = config

    def validate(self, records: list[QuestionCanonical]) -> tuple[list[QuestionCanonical], QAReport]:
        normalized_hashes: set[str] = set()
        approved: list[QuestionCanonical] = []
        rejected: list[QuestionCanonical] = []
        duplicate_records = 0
        reasons: dict[str, int] = {}

        for record in records:
            flags = self._basic_flags(record)
            norm_hash = self._question_hash(record.enunciado)
            if norm_hash in normalized_hashes:
                flags.append("duplicate_statement")
                duplicate_records += 1
            else:
                normalized_hashes.add(norm_hash)

            if record.confidence < self.config.min_confidence:
                flags.append("low_confidence")

            record.qa_flags = flags
            if flags:
                rejected.append(record)
                for flag in flags:
                    reasons[flag] = reasons.get(flag, 0) + 1
            else:
                approved.append(record)

        total = len(records)
        duplicate_ratio = (duplicate_records / total) if total else 0.0
        report = QAReport(
            total_records=total,
            approved_records=len(approved),
            rejected_records=len(rejected),
            duplicate_records=duplicate_records,
            duplicate_ratio=duplicate_ratio,
            min_confidence=self.config.min_confidence,
            reasons=reasons,
        )
        return approved, report

    def _basic_flags(self, record: QuestionCanonical) -> list[str]:
        flags: list[str] = []
        statement = record.enunciado.strip()
        if len(statement) < 40:
            flags.append("missing_or_short_statement")
        if statement and statement[:1].islower():
            flags.append("likely_truncated_statement")

        for alt in ["A", "B", "C", "D"]:
            value = getattr(record, alt).strip()
            if not value:
                flags.append(f"missing_alternative_{alt.lower()}")
                continue
            if ALT_COMMENTARY_LEAK_RE.search(value):
                flags.append(f"alternative_{alt.lower()}_contains_commentary")

        if not self.config.allow_empty_E and not record.E.strip():
            flags.append("missing_alternative_e")

        if not record.comentario.strip():
            flags.append("missing_commentary")
        if GENERIC_COMMENTARY_RE.search(record.comentario):
            flags.append("generic_commentary")

        if record.gabarito and record.gabarito not in {"A", "B", "C", "D", "E"}:
            flags.append("invalid_answer_letter")
        if not record.gabarito:
            flags.append("missing_answer_letter")
        return sorted(set(flags))

    @staticmethod
    def _question_hash(statement: str) -> str:
        normalized = " ".join(statement.casefold().split())
        return hashlib.sha1(normalized.encode("utf-8")).hexdigest()
