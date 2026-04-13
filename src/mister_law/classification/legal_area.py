from __future__ import annotations

import re

AREA_KEYWORDS: dict[str, tuple[str, ...]] = {
    "Etica Profissional": (
        "oab",
        "eoab",
        "estatuto da advocacia",
        "codigo de etica",
        "advocacia pro bono",
        "mandato",
        "substabelecimento",
        "honorarios",
        "advogado",
    ),
    "Direito Civil": (
        "obrigacao",
        "contrato",
        "posse",
        "propriedade",
        "responsabilidade civil",
        "familia",
        "sucessao",
    ),
    "Processo Civil": (
        "competencia",
        "recurso",
        "peticao inicial",
        "tutela provisoria",
        "coisa julgada",
        "cumprimento de sentenca",
        "execucao",
    ),
    "Direito do Consumidor": (
        "consumidor",
        "fornecedor",
        "cdc",
        "pratica abusiva",
        "vicio do produto",
        "fato do produto",
    ),
    "Direito Constitucional": (
        "constituicao",
        "direitos fundamentais",
        "controle de constitucionalidade",
        "separacao dos poderes",
        "mandado de seguranca",
        "cf/1988",
    ),
}


def _ascii_fold(text: str) -> str:
    replacements = {
        "á": "a",
        "à": "a",
        "ã": "a",
        "â": "a",
        "é": "e",
        "ê": "e",
        "í": "i",
        "ó": "o",
        "ô": "o",
        "õ": "o",
        "ú": "u",
        "ç": "c",
    }
    folded = text.casefold()
    for src, dst in replacements.items():
        folded = folded.replace(src, dst)
    return folded


def classify_area(text: str) -> str:
    lowered = _ascii_fold(text)
    best_area = ""
    best_score = 0
    for area, keywords in AREA_KEYWORDS.items():
        score = sum(1 for keyword in keywords if keyword in lowered)
        if score > best_score:
            best_area = area
            best_score = score
    return best_area


def extract_article_reference(text: str) -> str:
    patterns = [
        r"\bart\.?\s*\d+[A-Za-z0-9º°\-]*\b",
        r"\bartigo\s+\d+[A-Za-z0-9º°\-]*\b",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return match.group(0)
    return ""
