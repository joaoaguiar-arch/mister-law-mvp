from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class SourceTrace:
    origem: str
    exame: str
    caderno: str
    pagina: int
    hash_bloco: str
    url_fonte: str

    def to_dict(self) -> dict[str, str | int]:
        return {
            "origem": self.origem,
            "exame": self.exame,
            "caderno": self.caderno,
            "pagina": self.pagina,
            "hash_bloco": self.hash_bloco,
            "url_fonte": self.url_fonte,
        }


@dataclass(slots=True)
class QuestionCanonical:
    enunciado: str
    A: str
    B: str
    C: str
    D: str
    E: str
    gabarito: str
    comentario: str
    area: str
    artigo: str
    source_trace: SourceTrace | None = None
    confidence: float = 0.0
    qa_flags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, str]:
        # Schema final pactuado para dataset de distribuicao.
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

    def to_internal_dict(self) -> dict[str, str | float | list[str] | dict[str, str | int]]:
        data: dict[str, str | float | list[str] | dict[str, str | int]] = {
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
        data["confidence"] = round(self.confidence, 4)
        data["qa_flags"] = self.qa_flags
        data["source_trace"] = self.source_trace.to_dict() if self.source_trace else {}
        return data


@dataclass(slots=True)
class ArticleIncidence:
    exame_id: str
    materia: str
    artigo_norm: str
    diploma: str
    qtd_ocorrencias: int
    taxa_incidencia: float

    def to_dict(self) -> dict[str, str | int | float]:
        return {
            "exame_id": self.exame_id,
            "materia": self.materia,
            "artigo_norm": self.artigo_norm,
            "diploma": self.diploma,
            "qtd_ocorrencias": self.qtd_ocorrencias,
            "taxa_incidencia": round(self.taxa_incidencia, 4),
        }


@dataclass(slots=True)
class StyleProfileJoao:
    formalidade_alta: bool
    conectores_alvo: dict[str, int]
    densidade_normativa_alvo: float
    periodo_medio_palavras: float
    termos_juridicos_referencia: int
    notas_estilo: str

    def to_dict(self) -> dict[str, str | float | bool | dict[str, int] | int]:
        return {
            "formalidade_alta": self.formalidade_alta,
            "conectores_alvo": self.conectores_alvo,
            "densidade_normativa_alvo": round(self.densidade_normativa_alvo, 4),
            "periodo_medio_palavras": round(self.periodo_medio_palavras, 2),
            "termos_juridicos_referencia": self.termos_juridicos_referencia,
            "notas_estilo": self.notas_estilo,
        }


@dataclass(slots=True)
class ProductPack:
    materia: str
    faixa_temas: list[str]
    qtd_questoes: int
    nivel_dificuldade: str
    cobertura_artigos: list[str]
    assets_word_pdf: dict[str, str]

    def to_dict(self) -> dict[str, str | int | list[str] | dict[str, str]]:
        return {
            "materia": self.materia,
            "faixa_temas": self.faixa_temas,
            "qtd_questoes": self.qtd_questoes,
            "nivel_dificuldade": self.nivel_dificuldade,
            "cobertura_artigos": self.cobertura_artigos,
            "assets_word_pdf": self.assets_word_pdf,
        }


@dataclass(slots=True)
class LandingBrief:
    avatar: str
    promessa: str
    provas_sociais: list[str]
    objecoes: list[str]
    cta: str
    criativos_meta: list[dict[str, str]]

    def to_dict(self) -> dict[str, str | list[str] | list[dict[str, str]]]:
        return {
            "avatar": self.avatar,
            "promessa": self.promessa,
            "provas_sociais": self.provas_sociais,
            "objecoes": self.objecoes,
            "cta": self.cta,
            "criativos_meta": self.criativos_meta,
        }
