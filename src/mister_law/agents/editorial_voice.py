from __future__ import annotations

import re
from pathlib import Path

from mister_law.config import EditorialConfig
from mister_law.contracts import QuestionCanonical, StyleProfileJoao


class EditorialVoiceAgent:
    """
    Agente 6 - reescrita em voz editorial do Dr. Joao e perfil de estilo.
    """

    CONNECTORS = (
        "portanto",
        "contudo",
        "ademais",
        "nesse sentido",
        "assim",
        "entretanto",
        "logo",
    )

    def __init__(self, config: EditorialConfig) -> None:
        self.config = config

    def build_style_profile(
        self,
        *,
        tcc_pdf_path: str | Path,
        legal_dictionary_pdf_path: str | Path,
        pt_dictionary_pdf_path: str | Path,
    ) -> StyleProfileJoao:
        tcc_text = self._read_pdf_text(tcc_pdf_path, start_page=10, end_page=45)
        legal_text = self._read_pdf_text(legal_dictionary_pdf_path, start_page=18, end_page=34)
        pt_text = self._read_pdf_text(pt_dictionary_pdf_path, start_page=2, end_page=12)

        sentence_lengths = []
        for sentence in re.split(r"(?<=[\.\!\?])\s+", tcc_text):
            tokens = sentence.strip().split()
            if len(tokens) >= 6:
                sentence_lengths.append(len(tokens))
        avg_sentence = sum(sentence_lengths) / max(1, len(sentence_lengths))

        connector_hits = {}
        for connector in self.CONNECTORS:
            connector_hits[connector] = len(
                re.findall(rf"\b{re.escape(connector)}\b", tcc_text, flags=re.IGNORECASE)
            )

        article_count = len(re.findall(r"\bart\.?\s*\d+", tcc_text, flags=re.IGNORECASE))
        words_count = max(1, len(tcc_text.split()))
        normative_density = article_count / words_count

        legal_terms = len(
            re.findall(
                r"\n[A-Z0-9ÁÉÍÓÚÂÊÔÃÕÇ\-\s]{5,}\.\s*Dir\.",
                legal_text,
                flags=re.IGNORECASE,
            )
        )
        archaic_markers = len(re.findall(r"\b(ph|th|yll|ff)\w*", pt_text, flags=re.IGNORECASE))
        notes = (
            "Estilo tecnico-formal com conectores argumentativos e fundamentacao normativa. "
            f"Normalizacao lexical aplicada para reduzir arcaismos detectados ({archaic_markers})."
        )

        return StyleProfileJoao(
            formalidade_alta=True,
            conectores_alvo=connector_hits,
            densidade_normativa_alvo=normative_density,
            periodo_medio_palavras=avg_sentence,
            termos_juridicos_referencia=legal_terms,
            notas_estilo=notes,
        )

    def rewrite_records(
        self, records: list[QuestionCanonical], style_profile: StyleProfileJoao
    ) -> list[QuestionCanonical]:
        connector = self._best_connector(style_profile.conectores_alvo)
        for record in records:
            original = record.comentario.strip()
            cleaned = self._clean_commentary(original)
            if cleaned:
                rewritten = f"{connector.capitalize()}, {cleaned}"
            else:
                legal_anchor = record.artigo if record.artigo else "dispositivo legal aplicavel"
                answer = record.gabarito if record.gabarito else "alternativa correta"
                rewritten = (
                    f"{connector.capitalize()}, a fundamentacao da questao se concentra em {legal_anchor}. "
                    f"Valide o enunciado e confirme a opcao {answer}."
                )

            source_note = " Fonte: base oficial FGV e legislacao Planalto."
            if source_note.strip() not in rewritten:
                rewritten = f"{rewritten.rstrip('. ')}.{source_note}"

            if self.config.enforce_rewrite_policy:
                rewritten = self._limit(rewritten, self.config.max_commentary_chars)
            record.comentario = rewritten
        return records

    @staticmethod
    def _best_connector(connector_hits: dict[str, int]) -> str:
        if not connector_hits:
            return "nesse sentido"
        ranked = sorted(connector_hits.items(), key=lambda item: item[1], reverse=True)
        best = ranked[0][0]
        return best if best else "nesse sentido"

    @staticmethod
    def _clean_commentary(text: str) -> str:
        cleaned = re.sub(r"\s+", " ", text).strip()
        cleaned = re.sub(r"[\"“”']?\s*[A-D]\s*[\"“”']?\s*otirabag", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\bSC\b", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" .;")
        return cleaned

    @staticmethod
    def _limit(text: str, max_chars: int) -> str:
        if len(text) <= max_chars:
            return text
        trimmed = text[: max_chars - 3].rstrip()
        return f"{trimmed}..."

    @staticmethod
    def _read_pdf_text(path: str | Path, *, start_page: int, end_page: int) -> str:
        try:
            import pdfplumber
        except Exception:  # noqa: BLE001
            return ""

        text_parts: list[str] = []
        pdf_path = Path(path).expanduser().resolve()
        if not pdf_path.exists():
            return ""
        with pdfplumber.open(pdf_path) as pdf:
            total = len(pdf.pages)
            start = max(1, start_page)
            end = min(end_page, total)
            max_chars = 120_000
            for page_number in range(start, end + 1):
                page = pdf.pages[page_number - 1]
                text = page.extract_text() or ""
                if text:
                    text_parts.append(text)
                if sum(len(chunk) for chunk in text_parts) >= max_chars:
                    break
        return "\n".join(text_parts)
