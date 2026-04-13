from __future__ import annotations

from collections import Counter

from mister_law.contracts import ArticleIncidence, LandingBrief, ProductPack, QuestionCanonical


class GrowthIntelligenceAgent:
    """
    Agente 8 - inteligencia de oferta e matriz de criativos para Meta Ads.
    """

    def build_landing_brief(
        self,
        *,
        records: list[QuestionCanonical],
        incidences: list[ArticleIncidence],
        packs: list[ProductPack],
        dr_name: str,
    ) -> LandingBrief:
        top_matter = self._top_matter(records)
        top_articles = [item for item in incidences[:5]]
        avg_confidence = (
            sum(record.confidence for record in records) / len(records) if records else 0.0
        )
        pack_lines = [f"{pack.materia}: {pack.qtd_questoes} questoes" for pack in packs]

        promise = (
            f"Passe na OAB 1a fase com pacotes por materia, comentarios estrategicos e "
            f"mapa de incidencia real de artigos ({top_matter})."
        )
        social_proof = [
            f"{len(records)} questoes validadas em pipeline editorial",
            f"Confianca media de qualidade: {avg_confidence:.2f}",
            "Rastreabilidade juridica: FGV + Planalto",
        ]
        social_proof.extend(pack_lines)

        objections = [
            "Nao sei por onde comecar nos temas mais cobrados",
            "Tenho medo de estudar sem base normativa objetiva",
            "Preciso de material enxuto e com alta retenção",
        ]

        cta = "Baixar amostra gratuita e receber mapa de incidencia por materia"

        creatives = []
        for index, article in enumerate(top_articles, start=1):
            creatives.append(
                {
                    "angulo": f"Incidencia real de {article.artigo_norm}",
                    "headline": (
                        f"OAB: {article.artigo_norm} caiu {article.qtd_ocorrencias}x em "
                        f"{article.materia}"
                    ),
                    "hook": "Pare de estudar no escuro: foco nos artigos que a FGV mais cobra.",
                    "cta": "Quero o caderno inteligente",
                    "ordem": str(index),
                }
            )

        if not creatives:
            creatives.append(
                {
                    "angulo": "Dominio por materia",
                    "headline": "Questoes comentadas com base oficial",
                    "hook": "Conteudo estrategico para acertar mais em menos tempo.",
                    "cta": "Quero minha amostra",
                    "ordem": "1",
                }
            )

        return LandingBrief(
            avatar=(
                f"Bacharel em Direito focado na 1a fase da OAB, com rotina intensa e "
                f"busca de aprovação objetiva com o suporte do {dr_name}."
            ),
            promessa=promise,
            provas_sociais=social_proof,
            objecoes=objections,
            cta=cta,
            criativos_meta=creatives,
        )

    @staticmethod
    def _top_matter(records: list[QuestionCanonical]) -> str:
        if not records:
            return "Materia Geral"
        counts = Counter(record.area or "Materia Geral" for record in records)
        return counts.most_common(1)[0][0]
