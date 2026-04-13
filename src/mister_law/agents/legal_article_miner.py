from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from urllib.error import URLError
from urllib.request import Request, urlopen

from mister_law.config import ArticleMinerConfig
from mister_law.contracts import ArticleIncidence, QuestionCanonical

ARTICLE_RE = re.compile(r"\bart\.?\s*(\d+[A-Za-z0-9\-º°]*)", flags=re.IGNORECASE)


@dataclass(slots=True)
class _ArticleRef:
    artigo_norm: str
    diploma: str
    snippet: str


class LegalArticleMinerAgent:
    """
    Agente 5 - mineracao de artigos e incidencia por materia/exame.
    """

    PLANALTO_URLS = {
        "Lei 8.906/1994": "https://www.planalto.gov.br/ccivil_03/leis/l8906.htm",
        "Lei 8.078/1990": "https://www.planalto.gov.br/ccivil_03/leis/l8078compilado.htm",
        "CF/1988": "https://www.planalto.gov.br/ccivil_03/constituicao/constituicao.htm",
        "CP": "https://www.planalto.gov.br/ccivil_03/decreto-lei/del2848compilado.htm",
    }

    def __init__(self, config: ArticleMinerConfig) -> None:
        self.config = config
        self._html_cache: dict[str, str] = {}

    def enrich_and_measure(
        self, records: list[QuestionCanonical]
    ) -> tuple[list[QuestionCanonical], list[ArticleIncidence]]:
        incidence_counter: Counter[tuple[str, str, str, str]] = Counter()
        totals_by_matter: Counter[tuple[str, str]] = Counter()

        for record in records:
            text = " ".join([record.enunciado, record.comentario, record.artigo]).strip()
            references = self._extract_references(text)
            if references and not record.artigo:
                record.artigo = references[0].artigo_norm

            exam_id = "EXAME_LOCAL"
            if record.source_trace and record.source_trace.exame:
                exam_id = record.source_trace.exame

            matter = record.area or "Geral"
            totals_by_matter[(exam_id, matter)] += 1

            for reference in references:
                incidence_counter[(exam_id, matter, reference.artigo_norm, reference.diploma)] += 1
                if reference.snippet and "planalto_confirmed" not in record.qa_flags:
                    record.qa_flags.append("planalto_confirmed")

        incidences: list[ArticleIncidence] = []
        for key, qtd in incidence_counter.items():
            exam_id, matter, article_norm, diploma = key
            total_matter = max(1, totals_by_matter[(exam_id, matter)])
            incidences.append(
                ArticleIncidence(
                    exame_id=exam_id,
                    materia=matter,
                    artigo_norm=article_norm,
                    diploma=diploma,
                    qtd_ocorrencias=qtd,
                    taxa_incidencia=qtd / total_matter,
                )
            )

        incidences.sort(
            key=lambda item: (item.materia, item.taxa_incidencia, item.qtd_ocorrencias),
            reverse=True,
        )
        return records, incidences

    def _extract_references(self, text: str) -> list[_ArticleRef]:
        refs: list[_ArticleRef] = []
        for match in ARTICLE_RE.finditer(text):
            raw = match.group(1)
            article_norm = f"art. {self._normalize_article_number(raw)}"
            diploma = self._infer_diploma(text)
            snippet = self._fetch_snippet(diploma, article_norm)
            refs.append(_ArticleRef(artigo_norm=article_norm, diploma=diploma, snippet=snippet))
        return refs

    @staticmethod
    def _normalize_article_number(raw: str) -> str:
        cleaned = raw.strip().lower().replace("º", "").replace("°", "")
        cleaned = re.sub(r"[^0-9a-z\-]", "", cleaned)
        return cleaned

    @staticmethod
    def _infer_diploma(text: str) -> str:
        lowered = text.casefold()
        if "eoab" in lowered or "estatuto da advocacia" in lowered or "oab" in lowered:
            return "Lei 8.906/1994"
        if "cdc" in lowered or "consumidor" in lowered:
            return "Lei 8.078/1990"
        if "constitui" in lowered or "cf" in lowered:
            return "CF/1988"
        if "codigo penal" in lowered or " cp" in lowered:
            return "CP"
        return "Lei 8.906/1994"

    def _fetch_snippet(self, diploma: str, article_norm: str) -> str:
        url = self.PLANALTO_URLS.get(diploma)
        if not url:
            return ""
        html = self._fetch_html(url)
        if not html:
            return ""

        text = self._html_to_text(html)
        if not text:
            return ""

        article_ref = article_norm.lower().replace("art.", "").strip()
        number_match = re.match(r"(\d+)", article_ref)
        if not number_match:
            return ""
        number = number_match.group(1)
        suffix = article_ref[len(number) :].strip()
        suffix = suffix.lstrip("o").strip()
        suffix_pattern = rf"\s*{re.escape(suffix)}" if suffix else ""
        pattern = re.compile(
            rf"(art\.?\s*{re.escape(number)}\s*(?:o)?{suffix_pattern}\b[^\n]{{0,420}})",
            flags=re.IGNORECASE,
        )
        match = pattern.search(text)
        if not match:
            return ""
        snippet = re.sub(r"\s+", " ", match.group(1)).strip()
        return snippet[:420]

    @staticmethod
    def _html_to_text(html: str) -> str:
        without_scripts = re.sub(r"<script.*?>.*?</script>", " ", html, flags=re.IGNORECASE | re.DOTALL)
        without_styles = re.sub(r"<style.*?>.*?</style>", " ", without_scripts, flags=re.IGNORECASE | re.DOTALL)
        text = re.sub(r"<[^>]+>", " ", without_styles)
        text = re.sub(r"&nbsp;", " ", text, flags=re.IGNORECASE)
        text = text.replace("º", "o").replace("°", "o")
        text = re.sub(r"\s+", " ", text)
        return text

    def _fetch_html(self, url: str) -> str:
        if url in self._html_cache:
            return self._html_cache[url]
        if len(self._html_cache) >= self.config.max_remote_fetches:
            return ""

        request = Request(
            url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0.0.0 Safari/537.36"
                )
            },
        )
        try:
            with urlopen(request, timeout=self.config.request_timeout_seconds) as response:
                raw = response.read()
                html = raw.decode("utf-8", errors="ignore")
                self._html_cache[url] = html
                return html
        except (URLError, OSError):
            return ""
