from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class TextSpan:
    text: str
    page_number: int
    source: str
    bbox: tuple[float, float, float, float] | None = None
    font_size: float | None = None


@dataclass(slots=True)
class PageText:
    page_number: int
    raw_text: str
    source: str
    spans: list[TextSpan] = field(default_factory=list)


@dataclass(slots=True)
class QuestionRecord:
    enunciado: str
    A: str
    B: str
    C: str
    D: str
    E: str
    gabarito: str = ""
    comentario: str = ""
    area: str = ""
    artigo: str = ""
    page_start: int = 0
    page_end: int = 0
    confidence: float = 0.0

    def to_dict(self) -> dict[str, str]:
        return {
            "enunciado": self.enunciado,
            "A": self.A,
            "B": self.B,
            "C": self.C,
            "D": self.D,
            "E": self.E,
            "gabarito": self.gabarito,
            "comentario": self.comentario,
            "area": self.area,
            "artigo": self.artigo,
        }

    def to_internal_dict(self) -> dict[str, str | float | int]:
        base: dict[str, str | float | int] = dict(self.to_dict())
        base.update(
            {
                "page_start": self.page_start,
                "page_end": self.page_end,
                "confidence": round(self.confidence, 4),
            }
        )
        return base
