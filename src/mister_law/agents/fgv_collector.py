from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from html import unescape
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urljoin
from urllib.request import Request, urlopen

from mister_law.contracts import SourceTrace


@dataclass(slots=True)
class FGVAsset:
    exame_id: str
    titulo: str
    url: str

    def to_dict(self) -> dict[str, str]:
        return {"exame_id": self.exame_id, "titulo": self.titulo, "url": self.url}


class FGVCollectorAgent:
    """
    Coleta links oficiais da FGV e normaliza rastreabilidade de fonte.
    """

    INDEX_URL = "https://oab.fgv.br/Default.aspx"
    EXAM_LINK_PATTERN = re.compile(
        r'href="(?P<href>[^"]*home\.aspx\?key=[^"]+)"[^>]*>\s*Clique aqui para acessar informações relativas ao (?P<label>[^<]+)',
        flags=re.IGNORECASE,
    )

    def collect_official_index(self, limit: int = 12) -> list[FGVAsset]:
        html = self._fetch(self.INDEX_URL)
        if not html:
            return []
        assets: list[FGVAsset] = []
        for match in self.EXAM_LINK_PATTERN.finditer(html):
            href = unescape(match.group("href")).strip()
            label = unescape(match.group("label")).strip()
            exam_id = self._extract_exam_id(label)
            assets.append(
                FGVAsset(
                    exame_id=exam_id,
                    titulo=label,
                    url=urljoin(self.INDEX_URL, href),
                )
            )
            if len(assets) >= limit:
                break
        return assets

    def build_source_trace(
        self,
        *,
        exam_id: str,
        caderno: str,
        pagina: int,
        block_text: str,
        source_url: str,
        origem: str = "FGV",
    ) -> SourceTrace:
        block_hash = hashlib.sha1(block_text.encode("utf-8")).hexdigest()[:16]
        return SourceTrace(
            origem=origem,
            exame=exam_id,
            caderno=caderno,
            pagina=pagina,
            hash_bloco=block_hash,
            url_fonte=source_url,
        )

    def build_local_trace(self, pdf_path: Path, page: int, block_text: str) -> SourceTrace:
        source_url = f"local://{pdf_path.name}"
        return self.build_source_trace(
            exam_id="EXAME_LOCAL",
            caderno="tipo_unico",
            pagina=page,
            block_text=block_text,
            source_url=source_url,
        )

    @staticmethod
    def _extract_exam_id(label: str) -> str:
        if "46" in label:
            return "46"
        match = re.search(r"\b(\d{2})[ºo]?\s*EXAME", label, flags=re.IGNORECASE)
        if match:
            return match.group(1)
        roman = re.search(r"\b([XVI]+)\s*EXAME", label, flags=re.IGNORECASE)
        if roman:
            return roman.group(1).upper()
        return "DESCONHECIDO"

    @staticmethod
    def _fetch(url: str) -> str:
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
            with urlopen(request, timeout=15) as response:
                return response.read().decode("utf-8", errors="ignore")
        except (OSError, URLError):
            return ""
