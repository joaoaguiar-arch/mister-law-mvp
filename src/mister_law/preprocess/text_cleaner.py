from __future__ import annotations

import re
import unicodedata

from mister_law.config import DetectionConfig
from mister_law.models import PageText


def _normalize_text(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text)
    normalized = normalized.replace("\u00ad", "")
    normalized = normalized.replace("\ufeff", "")
    normalized = normalized.replace("\x00", "")
    return normalized


def _fix_hyphenation(text: str) -> str:
    # Remove quebra de linha com hifen em palavras separadas por layout.
    return text.replace("-\n", "")


def _fix_common_encoding_noise(text: str) -> str:
    replacements = {
        "Ã§": "ç",
        "Ã£": "ã",
        "Ã¡": "á",
        "Ã©": "é",
        "Ãª": "ê",
        "Ã³": "ó",
        "Ãº": "ú",
        "â€“": "-",
        "â€œ": '"',
        "â€\x9d": '"',
    }
    for wrong, right in replacements.items():
        text = text.replace(wrong, right)
    return text


def _fix_ligature_drop_noise(text: str) -> str:
    # Correcoes orientadas aos erros mais recorrentes do PDF-base OAB.
    replacements = {
        " a rmativa": " afirmativa",
        " armativa": " afirmativa",
        " conit": " conflit",
        " conitos": " conflitos",
        " inu": " influ",
        " noticação": " notificação",
        " prossional": " profissional",
        " suciente": " suficiente",
        " beneci": " benefici",
        " conança": " confiança",
    }
    for wrong, right in replacements.items():
        text = text.replace(wrong, right)
    # protege casos no inicio da linha
    text = re.sub(r"\barmativa\b", "afirmativa", text, flags=re.IGNORECASE)
    text = re.sub(r"\bconitava\b", "conflitava", text, flags=re.IGNORECASE)
    text = re.sub(r"\bconitos\b", "conflitos", text, flags=re.IGNORECASE)
    text = re.sub(r"\bprossional\b", "profissional", text, flags=re.IGNORECASE)
    text = re.sub(r"\bsuciente\b", "suficiente", text, flags=re.IGNORECASE)
    text = re.sub(r"\bnoticação\b", "notificação", text, flags=re.IGNORECASE)
    text = re.sub(r"\bconança\b", "confiança", text, flags=re.IGNORECASE)
    text = re.sub(r"\bbeneci", "benefici", text, flags=re.IGNORECASE)
    text = re.sub(r"\bns econômicos\b", "fins econômicos", text, flags=re.IGNORECASE)
    return text


def remove_noise_lines(text: str, config: DetectionConfig) -> str:
    lines: list[str] = []
    for raw_line in text.splitlines():
        line = " ".join(raw_line.split()).strip()
        if not line:
            continue
        lowered = line.casefold()
        if any(marker in lowered for marker in config.noise_markers):
            continue
        lines.append(line)
    return "\n".join(lines)


def clean_page(page: PageText, config: DetectionConfig) -> PageText:
    text = _normalize_text(page.raw_text)
    text = _fix_hyphenation(text)
    text = _fix_common_encoding_noise(text)
    text = _fix_ligature_drop_noise(text)
    text = remove_noise_lines(text, config=config)
    return PageText(
        page_number=page.page_number,
        raw_text=text,
        source=page.source,
        spans=page.spans,
    )
