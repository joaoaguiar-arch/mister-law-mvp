from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from mister_law.models import QuestionRecord


class LLMFallback(Protocol):
    """
    Interface para fallback de IA quando o parser estrutural falha.
    """

    def repair(self, raw_block: str) -> QuestionRecord | None:
        ...


@dataclass(slots=True)
class NoOpFallback:
    """
    Fallback padrão: não faz chamada externa.
    """

    def repair(self, raw_block: str) -> QuestionRecord | None:
        return None
